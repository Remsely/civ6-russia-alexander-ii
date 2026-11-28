from pathlib import Path

from lupa import LuaRuntime


def make_city_panel():
    lua = LuaRuntime()
    lua.execute(r'''
        local function label(value, suffix)
            return string.format("%+d", value) .. suffix
        end
        function include(name)
            assert(name == "Civ6Common")
            -- Civ6Common formats the supplied multiplier without rounding.
            function GetColorPercentString(multiplier)
                if multiplier > 1 then
                    return "[COLOR:StatGoodCS]+" .. tostring((multiplier - 1) * 100) .. "%[ENDCOLOR]"
                elseif multiplier < 1 then
                    return "[COLOR:StatBadCS]-" .. tostring((1 - multiplier) * 100) .. "%[ENDCOLOR]"
                end
                return "[COLOR:StatNormalCS]100%[ENDCOLOR]"
            end
        end
        Locale = {
            ToNumber = function(value) return label(value, "") end,
            Lookup = function(tag, param)
                if tag == "LOC_HUD_CITY_OTHER_GROWTH_BONUSES" then
                    return "Другие бонусы к росту"
                end
                assert(param.Name == "Value")
                if tag == "LOC_REMSELY_ZEMSTVO_GROWTH_TOOLTIP" then
                    return param.Value .. " Бонус к росту от земств"
                end
                local suffix = tag == "LOC_CITY_YIELD_FROM_GAMEEFFECTS_TOOLTIP"
                    and " от модификаторов" or " от железнодорожной сети"
                return label(param.Value, suffix)
            end,
        }
        GameInfo = {
            Eras = {ERA_INDUSTRIAL = {Index = 4}},
            ModifierArguments = function()
                local entries = {
                    {ModifierId = "OTHER_MODIFIER", Name = "Amount", Value = "15"},
                    {ModifierId = "REMSELY_ZEMSTVO_GROWTH", Name = "Amount", Value = "10"},
                }
                local position = 0
                return function()
                    position = position + 1
                    return entries[position]
                end
            end,
        }
        function newGrid()
            return {
                GetToolTipString = function(self) return self.text end,
                SetToolTipString = function(self, text) self.text = text end,
            }
        end
        production, gold, food = newGrid(), newGrid(), newGrid()
        ContextPtr = {
            LookUpControl = function(_, path)
                return ({
                    ["/InGame/CityPanel/ProductionGrid"] = production,
                    ["/InGame/CityPanel/GoldGrid"] = gold,
                    ["/InGame/CityPanel/FoodGrid"] = food,
                })[path]
            end,
            SetShutdown = function(_, callback) shutdown = callback end,
        }
        LuaEvents = {CityPanel_LiveCityDataChanged = {
            Add = function(callback) refresh = callback end,
            Remove = function(callback) assert(callback == refresh); refresh = nil end,
        }}
        city = {
            GetOwner = function() return 0 end,
            GetX = function() return 25 end,
            GetY = function() return 6 end,
            GetAssignedGovernor = function() return assignedGovernor end,
        }
        playerEra = 4
        assignedGovernor = {}
        Players = {[0] = {GetEra = function() return playerEra end}}
        Game = {GetLocalPlayer = function() return 0 end}
        UI = {GetHeadSelectedCity = function() return city end}
        activeLeader = "LEADER_REMSELY_ALEXANDER_II"
        PlayerConfigurations = {[0] = {GetLeaderTypeName = function() return activeLeader end}}
        properties = {
            REMSELY_RAIL_CITY_OWN_BIT_1 = 1,
            REMSELY_RAIL_CITY_OWN_BIT_4 = 1,
            REMSELY_RAIL_CITY_FOREIGN_BIT_2 = 1,
        }
        Map = {GetPlot = function(x, y)
            assert(x == 25 and y == 6)
            return {GetProperty = function(_, key) return properties[key] end}
        end}
    ''')
    lua.execute(Path('mod/UI/RemselysAlexanderII_CityYields.lua').read_text(encoding='utf-8'))
    return lua


def test_city_panel_splits_railway_yields_from_the_native_modifier_total():
    lua = make_city_panel()
    lua.execute(r'''
        local header = "Количество производства[NEWLINE][NEWLINE]"
        local tiles = "+74 от обрабатываемых клеток"
        local amenities = "+24% от довольства"
        local data = {
            ProductionPerTurnToolTip = tiles .. "[NEWLINE]+8 от модификаторов[NEWLINE]" .. amenities,
            GoldPerTurnToolTip = "+2 от модификаторов",
        }
        production.text = header .. data.ProductionPerTurnToolTip
        gold.text = data.GoldPerTurnToolTip
        refresh(data, true)
        local expected = header .. tiles .. "[NEWLINE]+3 от модификаторов[NEWLINE]"
            .. "+5 от железнодорожной сети[NEWLINE]" .. amenities
        assert(production.text == expected, production.text)
        assert(gold.text == "+2 от железнодорожной сети", gold.text)
        refresh(data, true)
        assert(production.text == expected and gold.text == "+2 от железнодорожной сети")

        data.ProductionPerTurnToolTip = tiles
        production.text = header .. tiles
        refresh(data, true)
        assert(production.text == header .. tiles)

        production.text = "a different tooltip"
        refresh(data, true)
        assert(production.text == "a different tooltip")

        production.text = tiles
        activeLeader = "LEADER_PETER_GREAT"
        refresh(data, true)
        assert(production.text == tiles)
        activeLeader = "LEADER_REMSELY_ALEXANDER_II"
        properties = {}
        refresh(data, true)
        assert(production.text == tiles)
        shutdown()
        assert(refresh == nil)
    ''')


def test_city_panel_splits_zemstvo_growth_without_rounding_other_bonuses():
    lua = make_city_panel()
    lua.execute(r'''
        local lineBreak = "[NEWLINE]"
        local heading = "Количество пищи" .. lineBreak .. lineBreak
        local breakdown = "+36 от обрабатываемых клеток"
        local amenities = "[COLOR:StatGoodCS]+16%[ENDCOLOR] Бонус к росту от довольства"
        local housing = "[COLOR:StatNormalCS]100%[ENDCOLOR] Множитель для жилья"
        local otherGrowth = " Другие бонусы к росту"
        local zemstvo = "[COLOR:StatGoodCS]+10%[ENDCOLOR] Бонус к росту от земств"
        local prefix = heading .. breakdown .. lineBreak .. amenities .. lineBreak
        local suffix = lineBreak .. housing
        local data = {
            FoodPerTurnToolTip = breakdown,
            OtherGrowthModifiers = 25/256,
        }

        food.text = prefix .. "[COLOR:StatGoodCS]+9.765625%[ENDCOLOR]" .. otherGrowth .. suffix
        refresh(data, true)
        assert(food.text == prefix .. zemstvo .. suffix, food.text)
        refresh(data, true)
        assert(food.text == prefix .. zemstvo .. suffix, "duplicate Zemstvo row")

        data.OtherGrowthModifiers = (25 + 32)/256
        food.text = prefix .. "[COLOR:StatGoodCS]+22.265625%[ENDCOLOR]" .. otherGrowth .. suffix
        refresh(data, true)
        local residual = "[COLOR:StatGoodCS]+12.5%[ENDCOLOR]" .. otherGrowth
        assert(food.text == prefix .. zemstvo .. lineBreak .. residual .. suffix, food.text)

        data.OtherGrowthModifiers = 0
        food.text = prefix .. "[COLOR:StatNormalCS]100%[ENDCOLOR]" .. otherGrowth .. suffix
        refresh(data, true)
        residual = "[COLOR:StatBadCS]-9.765625%[ENDCOLOR]" .. otherGrowth
        assert(food.text == prefix .. zemstvo .. lineBreak .. residual .. suffix, food.text)

        food.text = heading .. breakdown
        data.OtherGrowthModifiers = 25/256
        refresh(data, true)
        assert(food.text == heading .. breakdown .. lineBreak .. zemstvo, food.text)
    ''')


def test_city_panel_only_displays_zemstvo_growth_for_eligible_cities():
    lua = make_city_panel()
    lua.execute(r'''
        local native = "+36 от обрабатываемых клеток"
        local data = {FoodPerTurnToolTip = native, OtherGrowthModifiers = 25/256}
        food.text = native

        playerEra = 3
        refresh(data, true)
        assert(food.text == native, "pre-Industrial city should not gain a Zemstvo row")

        playerEra = 4
        assignedGovernor = nil
        refresh(data, true)
        assert(food.text == native, "city without an assigned governor should not gain a Zemstvo row")

        assignedGovernor = {}
        activeLeader = "LEADER_PETER_GREAT"
        refresh(data, true)
        assert(food.text == native, "other leaders should not gain a Zemstvo row")

        activeLeader = "LEADER_REMSELY_ALEXANDER_II"
        data.FoodSurplus = -1
        refresh(data, true)
        assert(food.text == native, "growth bonuses do not apply during a food deficit")
    ''')
