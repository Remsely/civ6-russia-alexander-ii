-- Identify the reform bonuses in the city panel after it builds the tooltips.
include("Civ6Common")

local MODIFIER_ROW = "LOC_CITY_YIELD_FROM_GAMEEFFECTS_TOOLTIP"
local RAILWAY_ROW = "LOC_REMSELY_RAILWAY_YIELD_TOOLTIP"
local ZEMSTVO_ROW = "LOC_REMSELY_ZEMSTVO_GROWTH_TOOLTIP"
local OTHER_GROWTH_LABEL = "LOC_HUD_CITY_OTHER_GROWTH_BONUSES"
local NEWLINE = "[NEWLINE]"
local BIT_WEIGHTS = {1, 2, 4, 8, 16, 32, 64, 128}
local RAILWAY_CONTROLS = {
	{control = "ProductionGrid", tooltip = "ProductionPerTurnToolTip", prefix = "REMSELY_RAIL_CITY_OWN_BIT_"},
	{control = "GoldGrid", tooltip = "GoldPerTurnToolTip", prefix = "REMSELY_RAIL_CITY_FOREIGN_BIT_"},
}

local zemstvoAmount
for argument in GameInfo.ModifierArguments() do
	if argument.ModifierId == "REMSELY_ZEMSTVO_GROWTH" and argument.Name == "Amount" then
		zemstvoAmount = tonumber(argument.Value)
		break
	end
end

local function FormatRow(tag, amount)
	return Locale.Lookup(tag, {Name = "Value", Value = amount})
end

local function EscapePattern(text)
	return (text:gsub("([%%%.%(%)%[%]%+%-%*%?%^%$])", "%%%1"))
end

local function GetModifierRowPattern()
	local sample = 1379
	local example = FormatRow(MODIFIER_ROW, sample)
	local number = Locale.ToNumber(sample, "+#.#;-#.#")
	local first, last = example:find(number, 1, true)
	if first == nil then return nil end
	return "^" .. EscapePattern(example:sub(1, first - 1)) .. "(.+)"
		.. EscapePattern(example:sub(last + 1)) .. "$"
end

local function SplitRailwayRow(breakdown, amount, modifierRowPattern)
	local lines = {}
	local found = false
	local railwayLine = FormatRow(RAILWAY_ROW, amount)
	local text = breakdown:gsub("\r\n", "\n"):gsub("%[NEWLINE%]", "\n")
	for line in (text .. "\n"):gmatch("([^\n]*)\n") do
		local row = line:match("^%s*(.-)%s*$")
		local value = row:match(modifierRowPattern)
		local modifierTotal = value and tonumber((value:gsub("−", "-")))
		if not found and modifierTotal ~= nil and FormatRow(MODIFIER_ROW, modifierTotal) == row then
			local remaining = modifierTotal - amount
			if remaining ~= 0 then lines[#lines + 1] = FormatRow(MODIFIER_ROW, remaining) end
			lines[#lines + 1] = railwayLine
			found = true
		else
			lines[#lines + 1] = line
		end
	end
	-- A missing row can mean the native yield cache has not refreshed yet.
	if found then return table.concat(lines, NEWLINE) end
end

local function GetCurrentTooltip(controlName, breakdown, sourceRow)
	if type(breakdown) ~= "string" or breakdown == "" then return end
	local control = ContextPtr:LookUpControl("/InGame/CityPanel/" .. controlName)
	local current = control and control:GetToolTipString()
	if type(current) ~= "string" or current:find(sourceRow, 1, true) then return end
	local first, last = current:find(breakdown, 1, true)
	if first then return control, current, first, last end
end

local function UpdateRailwayTooltips(data, city)
	local plot = Map.GetPlot(city:GetX(), city:GetY())
	if plot == nil then return end

	local modifierRowPattern
	for _, entry in ipairs(RAILWAY_CONTROLS) do
		local amount = 0
		for _, bit in ipairs(BIT_WEIGHTS) do
			if plot:GetProperty(entry.prefix .. bit) == 1 then amount = amount + bit end
		end
		local breakdown = data[entry.tooltip]
		if amount > 0 then
			local control, current, first, last = GetCurrentTooltip(entry.control, breakdown, FormatRow(RAILWAY_ROW, amount))
			if control then
				modifierRowPattern = modifierRowPattern or GetModifierRowPattern()
				if modifierRowPattern == nil then return end
				local detailed = SplitRailwayRow(breakdown, amount, modifierRowPattern)
				if detailed ~= nil then
					control:SetToolTipString(current:sub(1, first - 1) .. detailed .. current:sub(last + 1))
				end
			end
		end
	end
end

local function UpdateZemstvoTooltip(data, city, playerID)
	local total = data.OtherGrowthModifiers
	local player = Players[playerID]
	if type(data.FoodSurplus) == "number" and data.FoodSurplus < 0 then return end
	if zemstvoAmount == nil or type(total) ~= "number" or player == nil
		or player:GetEra() < GameInfo.Eras["ERA_INDUSTRIAL"].Index or city:GetAssignedGovernor() == nil then return end

	local value = "[COLOR:StatGoodCS]" .. Locale.ToNumber(zemstvoAmount, "+#;-#") .. "%[ENDCOLOR]"
	local zemstvoRow = FormatRow(ZEMSTVO_ROW, value)
	local control, current = GetCurrentTooltip("FoodGrid", data.FoodPerTurnToolTip, zemstvoRow)
	if control == nil then return end

	local label = Locale.Lookup(OTHER_GROWTH_LABEL)
	local totalRow = GetColorPercentString(1 + total, 2) .. " " .. label
	local first, last = current:find(totalRow, 1, true)
	if first then
		-- Growth amounts from the engine have 8 fractional bits. Subtract
		-- the applied share while showing the configured percentage.
		local remaining = total - math.floor(zemstvoAmount * 256 / 100) / 256
		local rows = zemstvoRow
		if remaining ~= 0 then
			rows = rows .. NEWLINE .. GetColorPercentString(1 + remaining, 2) .. " " .. label
		end
		control:SetToolTipString(current:sub(1, first - 1) .. rows .. current:sub(last + 1))
	elseif not current:find(label, 1, true) then
		-- The stock food tooltip does not list growth modifiers.
		control:SetToolTipString(current .. NEWLINE .. zemstvoRow)
	end
end

local function UpdateYieldTooltip(data, shown)
	if not shown or type(data) ~= "table" then return end
	local city = UI.GetHeadSelectedCity()
	local playerID = Game.GetLocalPlayer()
	if city == nil or city:GetOwner() ~= playerID then return end
	local config = PlayerConfigurations[playerID]
	if config == nil or config:GetLeaderTypeName() ~= "LEADER_REMSELY_ALEXANDER_II" then return end
	UpdateRailwayTooltips(data, city)
	UpdateZemstvoTooltip(data, city, playerID)
end

LuaEvents.CityPanel_LiveCityDataChanged.Add(UpdateYieldTooltip)
ContextPtr:SetShutdown(function()
	LuaEvents.CityPanel_LiveCityDataChanged.Remove(UpdateYieldTooltip)
end)
