-- Split railway income out of the native flat-modifier subtotal after the
-- city panel has built its tooltip. Keep the game's totals and other sources.
local MODIFIER_ROW = "LOC_CITY_YIELD_FROM_GAMEEFFECTS_TOOLTIP"
local RAILWAY_ROW = "LOC_REMSELY_RAILWAY_YIELD_TOOLTIP"
local NEWLINE = "[NEWLINE]"
local BIT_WEIGHTS = {1, 2, 4, 8, 16, 32, 64, 128}
local YIELD_CONTROLS = {
	{control = "ProductionGrid", tooltip = "ProductionPerTurnToolTip", prefix = "REMSELY_RAIL_CITY_OWN_BIT_"},
	{control = "GoldGrid", tooltip = "GoldPerTurnToolTip", prefix = "REMSELY_RAIL_CITY_FOREIGN_BIT_"},
}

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

local function UpdateYieldTooltip(data, shown)
	if not shown or type(data) ~= "table" then return end
	local city = UI.GetHeadSelectedCity()
	if city == nil or city:GetOwner() ~= Game.GetLocalPlayer() then return end
	local config = PlayerConfigurations[city:GetOwner()]
	if config == nil or config:GetLeaderTypeName() ~= "LEADER_REMSELY_ALEXANDER_II" then return end
	local plot = Map.GetPlot(city:GetX(), city:GetY())
	if plot == nil then return end

	local modifierRowPattern
	for _, entry in ipairs(YIELD_CONTROLS) do
		local amount = 0
		for _, bit in ipairs(BIT_WEIGHTS) do
			if plot:GetProperty(entry.prefix .. bit) == 1 then amount = amount + bit end
		end
		local breakdown = data[entry.tooltip]
		if amount > 0 and type(breakdown) == "string" and breakdown ~= "" then
			local control = ContextPtr:LookUpControl("/InGame/CityPanel/" .. entry.control)
			local current = control and control:GetToolTipString()
			local first, last
			if type(current) == "string" then first, last = current:find(breakdown, 1, true) end
			if first ~= nil and not current:find(FormatRow(RAILWAY_ROW, amount), 1, true) then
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

LuaEvents.CityPanel_LiveCityDataChanged.Add(UpdateYieldTooltip)
ContextPtr:SetShutdown(function()
	LuaEvents.CityPanel_LiveCityDataChanged.Remove(UpdateYieldTooltip)
end)
