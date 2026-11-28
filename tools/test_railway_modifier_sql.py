"""Verify the city railway modifiers and the preserved save-compatibility definitions."""
from pathlib import Path
import sqlite3
import zlib


def test_binary_modifiers_on_game_database():
    root = Path(__file__).resolve().parents[1]
    db = sqlite3.connect(':memory:')
    with sqlite3.connect(root / 'reference/game-db/DebugGameplay.sqlite') as src:
        src.backup(db)
    db.create_function('Make_Hash', 1, lambda value: zlib.crc32(str(value).encode()))
    db.execute('PRAGMA foreign_keys = ON')
    db.executescript((root / 'mod/Data/GameDefines.sql').read_text(encoding='utf-8'))
    assert not db.execute('PRAGMA foreign_key_check').fetchall()
    assert db.execute('''
        SELECT CollectionType, EffectType FROM DynamicModifiers
        WHERE ModifierType='MODIFIER_PLAYER_CITIES_ADJUST_CITY_YIELD_CHANGE'
    ''').fetchone() == ('COLLECTION_PLAYER_CITIES', 'EFFECT_ADJUST_CITY_YIELD_CHANGE')

    for category, yield_type in [('OWN', 'YIELD_PRODUCTION'), ('FOREIGN', 'YIELD_GOLD')]:
        prefix = f'REMSELY_REFORMS_RAIL_CITY_{category}_BIT_'
        rows = db.execute('''
            SELECT ModifierId, SubjectRequirementSetId, ModifierType, OwnerStackLimit
            FROM Modifiers WHERE ModifierId GLOB ?
        ''', (f'{prefix}*',)).fetchall()
        assert len(rows) == 8
        weights = []
        for modifier_id, reqset, modifier_type, owner_limit in rows:
            assert modifier_type == 'MODIFIER_PLAYER_CITIES_ADJUST_CITY_YIELD_CHANGE'
            assert owner_limit == 1
            modifier_args = dict(db.execute('SELECT Name, Value FROM ModifierArguments WHERE ModifierId=?', (modifier_id,)))
            assert modifier_args['YieldType'] == yield_type
            weight = int(modifier_args['Amount'])
            assert modifier_id == f'{prefix}{weight}'
            weights.append(weight)

            [(req, reqtype)] = db.execute('''
                SELECT RequirementId, RequirementType FROM RequirementSetRequirements JOIN Requirements USING (RequirementId)
                WHERE RequirementSetId=?
            ''', (reqset,)).fetchall()
            assert reqtype == 'REQUIREMENT_PLOT_PROPERTY_MATCHES'
            args = dict(db.execute('SELECT Name, Value FROM RequirementArguments WHERE RequirementId=?', (req,)))
            assert args == {'PropertyName': f'REMSELY_RAIL_CITY_{category}_BIT_{weight}', 'PropertyMinimum': '1'}

        assert sorted(weights) == [1, 2, 4, 8, 16, 32, 64, 128]
        for count in range(201):
            assert sum(w for w in weights if count & w) == count

    legacy_groups = [
        ('REMSELY_REFORMS_RAIL_OWN_[0-9]*', 200),
        ('REMSELY_REFORMS_RAIL_GOLD_[0-9]*', 200),
        ('REMSELY_REFORMS_RAIL_OWN_BIT_*', 8),
        ('REMSELY_REFORMS_RAIL_FOREIGN_BIT_*', 8),
    ]
    for pattern, count in legacy_groups:
        assert db.execute('''
            SELECT ModifierType, count(*) FROM Modifiers WHERE ModifierId GLOB ? GROUP BY ModifierType
        ''', (pattern,)).fetchall() == [('MODIFIER_PLAYER_ADJUST_PLOT_YIELD', count)]
    # Lua alone registers the new modifiers, and old saves must not trigger a trait reattach.
    assert db.execute("SELECT ModifierId FROM TraitModifiers WHERE ModifierId GLOB 'REMSELY_REFORMS_RAIL_*'").fetchall() == []
