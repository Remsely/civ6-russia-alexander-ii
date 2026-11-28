from pathlib import Path

from lupa import LuaRuntime


def test_city_panel_splits_railway_yields_from_the_native_modifier_total():
    lua = LuaRuntime()
    lua.execute(r'''
        local function label(value, suffix)
            return string.format("%+d", value) .. suffix
        end
        Locale = {
            ToNumber = function(value) return label(value, "") end,
            Lookup = function(tag, param)
                assert(param.Name == "Value")
                local suffix = tag == "LOC_CITY_YIELD_FROM_GAMEEFFECTS_TOOLTIP"
                    and " от модификаторов" or " от железнодорожной сети"
                return label(param.Value, suffix)
            end,
        }
        function newGrid()
            return {
                GetToolTipString = function(self) return self.text end,
                SetToolTipString = function(self, text) self.text = text end,
            }
        end
        production, gold = newGrid(), newGrid()
        ContextPtr = {
            LookUpControl = function(_, path)
                return ({
                    ["/InGame/CityPanel/ProductionGrid"] = production,
                    ["/InGame/CityPanel/GoldGrid"] = gold,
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
        }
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
    lua.execute(Path('mod/UI/RemselysAlexanderII_RailwayYield.lua').read_text(encoding='utf-8'))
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
