-- Encyclopedia overlay: session discovery is authoritative; rendering is read-only.
import "data/pokedexData"
local gfx <const> = playdate.graphics
local font <const> = gfx.font.new("/System/Fonts/Asheville-Sans-14-Bold")
Class("PokedexState"):extends(State)
function PokedexState:init(game)
    PokedexState.super.init(self,"pokedex")
    self.game,self.selected,self.phase=game,1,"closed"
    self.fronts={}
    self.crank = CrankScroll()
end
function PokedexState:enter(options)
    self.crank:reset()
    self.sourceDisplay = nil
    self.selected, self.phase, self.sideIndex = 1, "list", 1
    if options then
        assert(type(options) == "table" and type(options.onComplete) == "function",
            "guarded source encyclopedia display required")
        for index, entry in ipairs(PokedexData) do
            if entry.species == options.sourceSpecies then
                self.selected, self.phase = index, "entry"
                self.sourceDisplay = options
                self:playShownCry()
                return
            end
        end
        error("unknown source encyclopedia species")
    end
end
function PokedexState:exit()
    self.phase="closed"
    self.sourceDisplay = nil
    gfx.sprite.addDirtyRect(0,0,400,240)
end
function PokedexState:select(index)
    if self.phase~="list" then return false,"not-list" end
    if type(index)~="number" or index~=math.floor(index) or index<1 or index>151 then return false,"invalid-index" end
    self.selected=index;return true
end
function PokedexState:move(delta)
    if self.phase~="list" then return false,"not-list" end
    if delta~=1 and delta~=-1 and delta~=8 and delta~=-8 then return false,"invalid-step" end
    return self:select(math.max(1,math.min(151,self.selected+delta)))
end
PokedexState.SIDE_MENU={"DATA","CRY","AREA","QUIT"}
PokedexState.LIST_WINDOW=7
function PokedexState:listCount()
    local dex=self.game.session:pokedex()
    local maxSeen=0
    for index,entry in ipairs(PokedexData) do
        if dex.seen[entry.species] then maxSeen=index end
    end
    return maxSeen
end
function PokedexState:page(delta)
    if self.phase~="list" then return false,"not-list" end
    local count=self:listCount()
    if count<1 then return false,"empty" end
    local nextIndex=self.selected
    if nextIndex>count then nextIndex=count end
    nextIndex=nextIndex+delta
    if nextIndex<1 then nextIndex=1 end
    if nextIndex>count then nextIndex=count end
    self.selected=nextIndex
    return true
end
function PokedexState:visibleRange()
    local count=self:listCount()
    local window=PokedexState.LIST_WINDOW
    if count<1 then return 0,0 end
    local top=self.selected-3
    if top<1 then top=1 end
    if top>count-window+1 then top=math.max(1,count-window+1) end
    return top,math.min(count,top+window-1)
end
function PokedexState:openSide()
    if self.phase~="list" then return false,"not-list" end
    if not self:entryView().seen then return false,"unseen" end
    self.phase,self.sideIndex="side",1
    return true
end
function PokedexState:chooseSide()
    local choice=PokedexState.SIDE_MENU[self.sideIndex]
    if choice=="DATA" then return self:openEntry()
    elseif choice=="CRY" then self:cryForShown();return true
    elseif choice=="AREA" then self.phase="area";return true
    elseif choice=="QUIT" then self.phase="list";return self:back() end
    return false
end
function PokedexState:entryView()
    local entry=PokedexData[self.selected]
    if self.sourceDisplay then
        local owned <const> = self.game.session:pokedex().owned[entry.species] == true
        return {dex=entry.dex, species=entry.species, seen=true, owned=owned,
            name=entry.name, details=owned and entry or nil}
    end
    local seen, owned = self.game.session:dexFlags(entry.species)
    -- No undiscovered name/flavor escapes the view consumed by the UI.
    return {dex=entry.dex,species=entry.species,seen=seen,owned=owned,
        name=seen and entry.name or "----------",details=owned and entry or nil}
end
function PokedexState:openEntry()
    if self.phase~="list" and self.phase~="side" then return false,"not-list" end
    if not self:entryView().seen then return false,"unseen" end
    self.phase="entry"
    self:cryForShown()
    return true
end
function PokedexState:cryForShown()
    self:playShownCry()
end
function PokedexState:playShownCry()
    -- engine/menus/pokedex.asm ShowPokedexDataInternal calls PlayCry after the
    -- front sprite is on screen.
    if self.phase~="entry" and self.phase~="side" then return end
    local view = self:entryView()
    if view.seen and view.species and KantoAudio and KantoAudio.playCry then
        KantoAudio.playCry(view.species)
    end
end
function PokedexState:back()
    if self.sourceDisplay then
        local complete <const> = self.sourceDisplay.onComplete
        self.machine:pop()
        complete()
        return true
    end
    if self.phase=="entry" or self.phase=="area" or self.phase=="side" then
        self.crank:reset()
        self.phase = "list"
        return true
    end
    if self.phase=="list" then self.machine:pop();return true end
    return false,"closed"
end
function PokedexState:handleButton(button)
    if self.phase=="closed" then return end
    if self.sourceDisplay and button=="a" then self:back();return end
    if self.phase=="area" then
        if button=="a" or button=="b" then self.phase="list" end
        return
    end
    if self.phase=="side" then
        local count=#PokedexState.SIDE_MENU
        if button=="up" then self.sideIndex=(self.sideIndex-2)%count+1
        elseif button=="down" then self.sideIndex=self.sideIndex%count+1
        elseif button=="a" then self:chooseSide()
        elseif button=="b" then self.phase="list" end
        return
    end
    if self.phase=="entry" then
        if button=="a" or button=="b" then self:back() end
        return
    end
    if button=="b" then self:back()
    elseif button=="a" then self:openSide()
    elseif button=="up" then self:page(-1)
    elseif button=="down" then self:page(1)
    elseif button=="left" then self:page(-7)
    elseif button=="right" then self:page(7) end
end
function PokedexState:handleInput()
    if self.phase=="closed" then return end
    local keys={b=playdate.kButtonB,a=playdate.kButtonA,up=playdate.kButtonUp,down=playdate.kButtonDown,left=playdate.kButtonLeft,right=playdate.kButtonRight}
    for _,button in ipairs({"b","a","up","down","left","right"}) do
        if playdate.buttonJustPressed(keys[button]) then
            self.crank:reset()
            self:handleButton(button)
            return
        end
    end
    if self.phase=="list" then
        local count=self:listCount()
        if count>=5 then self.selected=self.crank:move(math.min(self.selected,count),count) end
    elseif self.phase=="side" and self.sideIndex then
        self.sideIndex=self.crank:move(self.sideIndex,#PokedexState.SIDE_MENU)
    end
end
function PokedexState:getSnapshot()
    local view=self:entryView()
    local top,bottom=self:visibleRange()
    local menu={}
    for index,label in ipairs(PokedexState.SIDE_MENU) do menu[index]=label end
    return {phase=self.phase,selected=self.selected,species=view.species,seen=view.seen,owned=view.owned,
        listCount=self:listCount(),visibleTop=top,visibleBottom=bottom,side=self.sideIndex or 1,
        sideMenu=menu,area=self.phase=="area" and view.name.."'s NEST" or nil,
        areaBody=self.phase=="area" and "AREA UNKNOWN" or nil}
end
function PokedexState:drawFront(species,cx,cy)
    local image=self.fronts[species]
    if not image then image=assert(gfx.image.new(PokemonArt.path(species,"front")),"missing Pokedex front: "..species);self.fronts[species]=image end
    local w,h=image:getSize()
    -- Every original pixel is an integer 2x2 block; never fit to a fractional scale.
    image:drawScaled(cx-w,cy-h,2)
end
function PokedexState:draw()
    if self.phase=="closed" then return end
    local x,y=gfx.getDrawOffset();local previousFont=gfx.getFont()
    gfx.setDrawOffset(0,0);gfx.setFont(font);gfx.clear(gfx.kColorWhite);gfx.setColor(gfx.kColorBlack)
    local view=self:entryView()
    if self.phase=="area" then
        gfx.drawText(view.name.."'s NEST",12,12)
        gfx.drawText("AREA UNKNOWN",12,48)
        gfx.drawText("A/B: Back",12,214)
    elseif self.phase=="list" or self.phase=="side" then
        local dex=self.game.session:pokedex();local seen,owned=0,0
        for _,entry in ipairs(PokedexData) do if dex.seen[entry.species] then seen=seen+1 end;if dex.owned[entry.species] then owned=owned+1 end end
        gfx.drawText("CONTENTS",12,6)
        gfx.drawLine(228,28,228,200)
        local top,bottom=self:visibleRange()
        if top>0 then
            for i=top,bottom do
                local e=PokedexData[i];local row=34+(i-top)*22
                gfx.drawText(i==self.selected and ">" or " ",8,row)
                gfx.drawText(string.format("%03d",i),24,row)
                gfx.drawText(dex.seen[e.species] and e.name or "----------",72,row)
                if dex.owned[e.species] then gfx.fillCircleAtPoint(210,row+8,3) end
            end
        end
        gfx.drawText("SEEN",244,34)
        gfx.drawText(string.format("%3d",seen),300,34)
        gfx.drawText("OWN",244,58)
        gfx.drawText(string.format("%3d",owned),300,58)
        gfx.drawLine(240,84,384,84)
        for index,label in ipairs(PokedexState.SIDE_MENU) do
            local mark=self.phase=="side" and index==self.sideIndex and ">" or " "
            gfx.drawText(mark.." "..label,244,96+(index-1)*22)
        end
        gfx.drawText("A: Choose   B: Back",12,214)
    else
        gfx.drawText(string.format("No.%03d  %s",view.dex,view.name),12,6)
        self:drawFront(view.species,330,80)
        if view.details then
            local e=view.details
            gfx.drawText(e.category.." POKEMON",12,32)
            gfx.drawText(string.format("HT %d'%02d\"",e.heightFeet,e.heightInches),12,55)
            gfx.drawText(string.format("WT %d.%d lb",e.weightTenthsLb//10,e.weightTenthsLb%10),12,78)
            for i,line in ipairs(e.lines) do gfx.drawText(line,12,104+(i-1)*16) end
        else
            gfx.drawText("NOT YET OWNED",12,55)
            gfx.drawText("Catch this POKEMON to record",12,146)
            gfx.drawText("its full encyclopedia entry.",12,168)
        end
        gfx.drawText("B: Back",12,221)
    end
    gfx.setFont(previousFont);gfx.setDrawOffset(x,y)
end
