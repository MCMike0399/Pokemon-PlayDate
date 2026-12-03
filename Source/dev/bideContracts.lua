-- Bide's actual GenV store/receipt/continuation lifecycle through SDK classes.
BideContracts={}
local function eq(a,b,label)assert(a==b,(label or "value")..": expected "..tostring(b)..", got "..tostring(a))end
local function sameRNG(before)local now=RulesRNG.snapshot();eq(now.state,before.state,"RNG state");eq(now.rolls,before.rolls,"RNG rolls")end
local function own(p,keys)p.moves,p.pp={},{};for _,k in ipairs(keys)do p.moves[#p.moves+1]=k;p.pp[k]=moveData[k].pp end end
local function settle(b)
    local lines={};local n=0
    while b:phase()=="script"do n=n+1;assert(n<300,"script stuck: "..tostring(b.message));assert(not b.pendingLearning,"unexpected learning")
        lines[#lines+1]=b.message;b.machine:get("script"):advance()
    end
    return table.concat(lines,"|")
end
local function fresh(p,e)
    local b=Battle(p or Pokemon("rattata",100),e or Pokemon("rattata",100));settle(b);own(b.player,{"bide"});own(b.enemy,{"harden"});return b
end
local function attempt(b,side)
    b:runScript(function()return b:resolveTurn({side=side or "player",actor=b[side or "player"],key="bide",move=moveData.bide,continuation=b.conditions:lockedKey(b[side or "player"])=="bide"})end)
    return settle(b)
end
local function auto(b)eq(b:phase(),"command");b:update();eq(b:phase(),"script");return settle(b)end
local function findSeed(fn)for i=1,10000 do if fn(RulesRNG.new(i))then return i end end;error("no bounded seed")end
function BideContracts.run()
    local report={ok=true,passed=0,failed=0,tests={}};local saved=RulesRNG.snapshot();local priorOwner=GameSession.activeRNGSession();local contexts={}
    local function test(name,fn)
        Autopilot.resetControls();local ok,why=pcall(fn);Autopilot.resetControls();report.tests[#report.tests+1]={name=name,ok=ok,error=not ok and tostring(why)or nil}
        if ok then report.passed=report.passed+1 else report.failed=report.failed+1;report.ok=false end
    end
    test("Added Bide117 exact GenV metadata preserves425 rows and prior forced-critical distinction",function()
        local count = 0
        for _, move in pairs(PartyBattleContracts.generatedCatalog()) do
            count = count + 1
            eq(type(move.contact), "boolean")
            eq(type(move.hasSecondary), "boolean")
            eq(type(move.ohko), "boolean")
        end
        eq(count, 425)
        local m=moveData.bide;eq(m.category,"physical");eq(m.type,"normal");eq(m.power,0);eq(m.accuracy,0);eq(m.pp,10);eq(m.priority,1)
        eq(m.targetId,7);eq(m.contact,true);eq(m.damageRule,"bide");eq(m.typeless,false);eq(moveData.stormThrow.willCrit,true)
    end)
    test("Actual public Bide stores2rounds releases3rd for160 and spends PP only once",function()
        local b=fresh();own(b.enemy,{"dragonRage"});RulesRNG.seed(2)
        assert(b:selectMove(1));settle(b);eq(b:getConditionsSnapshot().player.bide_turns,1);eq(b:getConditionsSnapshot().player.bide_damage,40);eq(b.player.hp,130);eq(b.player.pp.bide,9)
        auto(b);eq(b:getConditionsSnapshot().player.bide_turns,2);eq(b:getConditionsSnapshot().player.bide_damage,80);eq(b.player.hp,90);eq(b.player.pp.bide,9)
        local text=auto(b);assert(text:find("unleashed energy",1,true));eq(b.enemy.hp,10);eq(b.lastDamage,40) -- latest enemy DragonRage follows the release
        eq(b.player.hp,50);eq(b.player.pp.bide,9);eq(b.enemy.pp.dragonRage,7);eq(b:getConditionsSnapshot().player.bide_turns,0);eq(RulesRNG.snapshot().rolls,6)
    end)
    test("Isolated stores and always-hit fixed release take no rules draws",function()
        local b=fresh();local before=RulesRNG.snapshot();attempt(b);sameRNG(before)
        b:runScript(function()b:setDirection("enemy");b.currentMove=moveData.dragonRage;DirectDamage(DEFENDER,40):apply(b)end);settle(b)
        before=RulesRNG.snapshot();attempt(b);sameRNG(before);attempt(b);sameRNG(before);eq(b.enemy.hp,90);eq(b.lastDamage,80);eq(b.player.pp.bide,9)
    end)
    test("No incoming direct damage fails third attempt and clears lock without RNG",function()
        local b=fresh();local before=RulesRNG.snapshot();attempt(b);attempt(b);local text=attempt(b)
        assert(text:find("But it failed!",1,true));eq(b.enemy.hp,b.enemy.maxHP);eq(b.conditions:lockedKey(b.player),nil);eq(b.player.pp.bide,9);sameRNG(before)
    end)
    test("GenV Bide can store against Ghost but released Normal fixed hit is immune",function()
        local b=fresh(nil,Pokemon("gastly",100));local before=RulesRNG.snapshot();attempt(b);sameRNG(before)
        b:runScript(function()b:setDirection("enemy");b.currentMove=moveData.dragonRage;DirectDamage(DEFENDER,40):apply(b)end);settle(b)
        before=RulesRNG.snapshot();attempt(b);local hp=b.enemy.hp;local text=attempt(b)
        eq(b.enemy.hp,hp);assert(text:find("doesn't affect",1,true));eq(b.conditions:lockedKey(b.player),nil);sameRNG(before)
    end)
    test("Release ignores accuracy/evasion stages and does not use critical or variance",function()
        local b=fresh();attempt(b);b:runScript(function()b:setDirection("enemy");b.currentMove=moveData.dragonRage;DirectDamage(DEFENDER,30):apply(b)end);settle(b)
        b.player.statStages.acc=-6;b.enemy.statStages.eva=6;b.conditions:of(b.player).focusEnergy=true
        local before=RulesRNG.snapshot();attempt(b);attempt(b);eq(b.lastDamage,60);eq(b.enemy.hp,110);sameRNG(before)
    end)
    test("Fixed Bide release ignores Rock resistance and honors fullHP Sturdy",function()
        local e=Pokemon("geodude",100,{natureId=0,abilitySlot="second",heldItem="none"});local b=fresh(Pokemon("snorlax",100),e);attempt(b)
        b:runScript(function()b:setDirection("enemy");b.currentMove=moveData.seismicToss;DirectDamage(DEFENDER,100):apply(b);DirectDamage(DEFENDER,100):apply(b)end);settle(b)
        local before=RulesRNG.snapshot();attempt(b);local text=attempt(b);eq(e.hp,1);eq(b.lastDamage,189);assert(text:find("Sturdy",1,true));sameRNG(before)
    end)
    test("Stored damage is actual removedHP after Sturdy, not nominal40",function()
        local p=Pokemon("geodude",5,{natureId=0,abilitySlot="second",heldItem="none"});local b=fresh(p);own(b.enemy,{"dragonRage"});RulesRNG.seed(2)
        assert(b:selectMove(1));settle(b);eq(p.maxHP,19);eq(p.hp,1);eq(b:getConditionsSnapshot().player.bide_damage,18)
        own(b.enemy,{"harden"});auto(b);auto(b);eq(b.enemy.hp,134);eq(p.pp.bide,9)
    end)
    test("Each actual direct multi-hit contributes once: seed2 DoubleKick40+46=86",function()
        local b=fresh(Pokemon("snorlax",100));own(b.enemy,{"doubleKick"});RulesRNG.seed(2);assert(b:selectMove(1));settle(b)
        eq(b.player.maxHP-b.player.hp,86);eq(b:getConditionsSnapshot().player.bide_damage,86);eq(b.enemy.pp.doubleKick,29)
    end)
    test("Status residual/recoil/HPcost and healing never enter direct-attack pool",function()
        local b=fresh();attempt(b);b.effects:damage(b.player,1,"status");b.effects:damage(b.player,1,"recoil");b.effects:damage(b.player,1,"cost");b.effects:damage(b.player,1,"struggle-recoil")
        b.player:heal();eq(b:getConditionsSnapshot().player.bide_damage,0)
        b:runScript(function()b:setDirection("enemy");b.currentMove=moveData.dragonRage;DirectDamage(DEFENDER,10):apply(b)end);settle(b);b.player:heal()
        eq(b:getConditionsSnapshot().player.bide_damage,10);attempt(b);attempt(b);eq(b.enemy.hp,150)
    end)
    test("Actual poison residual during storage is excluded and release fails",function()
        local b=fresh();b.player.status="poison";RulesRNG.seed(2);assert(b:selectMove(1));settle(b);eq(b.player.hp,149);eq(b:getConditionsSnapshot().player.bide_damage,0)
        auto(b);local text=auto(b);assert(text:find("But it failed!",1,true));eq(b.player.hp,107);eq(b.enemy.hp,b.enemy.maxHP);eq(b.player.pp.bide,9);eq(RulesRNG.snapshot().rolls,3)
    end)
    test("Damage before first Bide action is not retroactively stored",function()
        local b=fresh();own(b.enemy,{"quickAttack"});b.player.spe,b.enemy.spe=1,100;RulesRNG.seed(2);assert(b:selectMove(1));local text=settle(b)
        assert(text:find("used QUICK ATTACK!",1,true)<text:find("used BIDE!",1,true));assert(b.player.hp<b.player.maxHP);eq(b:getConditionsSnapshot().player.bide_damage,0)
    end)
    test("Faster equal-priority predecessor still counts before actual release",function()
        local b=fresh(Pokemon("snorlax",100));own(b.enemy,{"quickAttack"});b.player.spe,b.enemy.spe=1,100;RulesRNG.seed(2)
        assert(b:selectMove(1));settle(b);eq(b:getConditionsSnapshot().player.bide_damage,0);auto(b);local previous=b:getConditionsSnapshot().player.bide_damage
        assert(previous>0);local before=b.player.hp;local eHP=b.enemy.hp;auto(b)
        local third=before-b.player.hp;assert(third>0);eq(eHP-b.enemy.hp,math.min(eHP,2*(previous+third)));eq(b.conditions:lockedKey(b.player),nil)
    end)
    test("Enemy Bide continuation skips AI selection and PP after lastPP first attempt",function()
        local b=fresh();own(b.player,{"harden"});own(b.enemy,{"bide"});b.enemy.pp.bide=1;RulesRNG.seed(2)
        assert(b:selectMove(1));settle(b);eq(b.enemy.pp.bide,0);eq(RulesRNG.snapshot().rolls,1)
        assert(b:selectMove(1));settle(b);eq(b:getConditionsSnapshot().enemy.bide_turns,2);eq(RulesRNG.snapshot().rolls,1)
        assert(b:selectMove(1));local text=settle(b);assert(text:find("But it failed!",1,true));eq(b.conditions:lockedKey(b.enemy),nil);eq(b.enemy.pp.bide,0);eq(RulesRNG.snapshot().rolls,1)
    end)
    test("Player lastPP Bide continues and never substitutes Struggle during lock",function()
        local b=fresh();b.player.pp.bide=1;RulesRNG.seed(2);assert(b:selectMove(1));settle(b);eq(b.player.pp.bide,0);eq(b:needsStruggle(),false)
        local before=RulesRNG.snapshot();eq(b:selectMove(0),false);sameRNG(before);auto(b);auto(b);eq(b.player.pp.bide,0);eq(b:needsStruggle(),true);assert(b:selectMove(0));settle(b)
    end)
    test("Public forged keys/slots and alternate selection cannot bypass Bide lock",function()
        local b=fresh();own(b.player,{"bide","tackle"});assert(b:selectMove(1));settle(b);local before=RulesRNG.snapshot();local pool=b:getConditionsSnapshot().player.bide_damage
        for _,index in ipairs({0,2,-1,99,"bide",{key="bide"}})do eq(b:selectMove(index),false)end
        eq(b:beginSelection("party"),false);eq(b:beginSelection("bag"),false);eq(b:tryRun(),false);eq(b:getConditionsSnapshot().player.bide_damage,pool);sameRNG(before)
    end)
    test("Flinch during continuation aborts entire Bide before PP without release",function()
        local b=fresh();attempt(b);b.player.flinched=true;local before=RulesRNG.snapshot();attempt(b)
        eq(b.conditions:lockedKey(b.player),nil);eq(b.player.pp.bide,9);eq(b.enemy.hp,b.enemy.maxHP);sameRNG(before)
    end)
    test("Sleep continuation aborts stored state without spending extra PP",function()
        local b=fresh();attempt(b);b.player.status,b.player.statusTurns,b.player.sleepDuration="sleep",1,1;local before=RulesRNG.snapshot();attempt(b)
        eq(b.conditions:lockedKey(b.player),nil);eq(b.player.pp.bide,9);eq(b.player.statusTurns,0);sameRNG(before)
    end)
    test("Full paralysis continuation aborts and only draws status chance",function()
        local b=fresh();attempt(b);b.player.status="paralyze";RulesRNG.seed(findSeed(function(r)return r:random(1,4)==1 end));attempt(b)
        eq(b.conditions:lockedKey(b.player),nil);eq(b.player.pp.bide,9);eq(RulesRNG.snapshot().rolls,1)
    end)
    test("Frozen continuation aborts without extraPP and only thaw chance draw",function()
        local b=fresh();attempt(b);b.player.status="freeze";RulesRNG.seed(findSeed(function(r)return r:random(1,5)~=1 end));attempt(b)
        eq(b.conditions:lockedKey(b.player),nil);eq(b.player.pp.bide,9);eq(RulesRNG.snapshot().rolls,1)
    end)
    test("Confusion self-hit aborts Bide and is never an incoming opposing receipt",function()
        local b=fresh(Pokemon("snorlax",100));attempt(b);b.player.confusion=2;RulesRNG.seed(1);attempt(b)
        eq(b.conditions:lockedKey(b.player),nil);eq(b.player.pp.bide,9);eq(b.enemy.hp,b.enemy.maxHP);eq(RulesRNG.snapshot().rolls,2)
    end)
    test("First sleep interruption never creates Bide or consumes its firstPP",function()
        local b=fresh();b.player.status,b.player.statusTurns,b.player.sleepDuration="sleep",1,1;local before=RulesRNG.snapshot();attempt(b)
        eq(b.conditions:lockedKey(b.player),nil);eq(b.player.pp.bide,10);sameRNG(before)
    end)
    test("Faint/clearVolatiles/new battle and codec cannot preserve Bide pool",function()
        local p=Pokemon("rattata",100);local b=fresh(p);attempt(b);local record=assert(PokemonCodec.encode(p));eq(record.bide,nil)
        p.hp=0;b:runScript(function()b:setDirection("enemy");return b:handleFaint("player")end);settle(b);eq(b.conditions:lockedKey(p),nil)
        p:fullRestore();b=fresh(p);attempt(b);b:clearVolatiles();eq(b.conditions:lockedKey(p),nil);b=fresh(p);eq(b:getConditionsSnapshot().player.bide_damage,0)
    end)
    test("Forced replacement after Bide user faint leaves no stale lock on bench",function()
        local p,q=Pokemon("rattata",5),Pokemon("pidgey",100);local party=Party();assert(party:add(p));assert(party:add(q));local b=Battle(p,Pokemon("rattata",100),nil,{party=party});settle(b)
        own(p,{"bide"});own(b.enemy,{"dragonRage"});assert(b:selectMove(1));settle(b);eq(b:phase(),"forcedSwitch");eq(b.conditions:lockedKey(p),nil)
        assert(b:chooseParty(2));settle(b);eq(b.player,q);eq(b.conditions:lockedKey(q),nil)
    end)
    test("Repeated scene draws and snapshots cannot advance storage or release",function()
        local b=fresh();attempt(b);local scene=BattleScene(b);scene:enter();local before=RulesRNG.snapshot();local pp=b.player.pp.bide
        for _=1,30 do scene:draw();eq(b:getConditionsSnapshot().player.bide_turns,1);eq(b.player.pp.bide,pp)end
        sameRNG(before);scene:exit();b:clearVolatiles();eq(b:getConditionsSnapshot().player.bide_turns,0)
    end)
    test("Actual level learning can forget Bide during lock; private continuation retains stored identity",function()
        local g=GameContext();contexts[#contexts+1]=g;local p=Pokemon("squirtle",7);assert(g:recruit(p));own(p,{"bide","tackle","tailWhip","withdraw"})
        -- evos_moves.asm Squirtle learns BUBBLE at 8. Codec rejects XP past the next level.
        assert(g.session:setIntro({stage="done",starter="squirtle",rivalStarter="bulbasaur",rivalOutcome=true}));p.xp=p:xpForLevel(8)-1
        local e,reserve=Pokemon("rattata",1),Pokemon("metapod",5);e.hp=1;own(e,{"takeDown"});own(reserve,{"harden"});local enemies=Party();assert(enemies:add(e));assert(enemies:add(reserve))
        g.machine:register("overworld",State("overworld"));g.machine:register("learning",LearningState(g));local owner=BattleState(g);g.machine:register("battle",owner)
        g.machine:change("battle",p,e,{name="BIDE LEARN",markInteracted=function()end},enemies);local b=owner.battle;settle(b);RulesRNG.seed(1);assert(b:selectMove(1))
        local n=0;while b:phase()=="script"and not b.pendingLearning do n=n+1;assert(n<100);b.machine:get("script"):advance()end
        assert(b.pendingLearning,"actual XP Bubble choice");eq(b:getConditionsSnapshot().player.bide_turns,1);eq(b:getConditionsSnapshot().player.bide_damage,3)
        local context=b.effects.round;local rng=RulesRNG.snapshot();assert(owner:openPendingLearning());local l=g.machine:get("learning");l:handleInput();eq(l.phase,"ask")
        l.menu.onSelect(1);l.menu.onSelect(1);l.menu.onSelect(1);eq(l.phase,"message");eq(p.moves[1],"bubble");eq(p.pp.bide,nil)
        for _=1,10 do g.machine:update();g.machine:draw()end;eq(b.effects.round,context);sameRNG(rng)
        assert(l.dialog.onComplete)();l:handleInput();eq(g.machine:getCurrent(),"battle");settle(b);eq(b.enemy,reserve);eq(b:phase(),"command")
        eq(p:hasMove("bide"),false);auto(b);eq(b:getConditionsSnapshot().player.bide_turns,2);eq(p:hasMove("bide"),false)
        auto(b);eq(reserve.hp,14);eq(p.moves[1],"bubble");eq(p.pp.bubble,30);eq(p.pp.bide,nil);eq(#p.moves,4);eq(b.conditions:lockedKey(p),nil)
    end)
    test("Valid session Bide lock rejects bag/run/ball/voluntaryswitch atomically",function()
        local g=GameContext();contexts[#contexts+1]=g;local p,q=Pokemon("squirtle",100),Pokemon("pidgey",100);assert(g:recruit(p));assert(g:recruit(q))
        assert(g.session:setIntro({stage="done",starter="squirtle",rivalStarter="bulbasaur",rivalOutcome=true}));assert(g.session:inventory():add("potion",1));assert(g.session:inventory():add("pokeBall",1))
        own(p,{"bide"});local e=Pokemon("metapod",100);own(e,{"harden"});local b=Battle(p,e,nil,{party=g.session:party(),session=g.session});settle(b);assert(b:selectMove(1));settle(b)
        local before=RulesRNG.snapshot();local hp=p.hp;eq(b:chooseParty(2),false);eq(b:useItem("potion",1),false);eq(b:throwBall("pokeBall"),false);eq(b:tryRun(),false)
        eq(g.session:party():active(),p);eq(p.hp,hp);eq(g.session:inventory():quantity("potion"),1);eq(g.session:inventory():quantity("pokeBall"),1);eq(b:getConditionsSnapshot().player.bide_turns,1);sameRNG(before)
    end)
    test("Bide release contact invokes Static once after actual fixed HP removed",function()
        local b=fresh(nil,Pokemon("pikachu",100));attempt(b)
        b:runScript(function()b:setDirection("enemy");b.currentMove=moveData.dragonRage;DirectDamage(DEFENDER,10):apply(b)end);settle(b);attempt(b)
        RulesRNG.seed(findSeed(function(r)return r:random(0,99)<30 end));attempt(b);eq(b.lastDamage,20);eq(b.player.status,"paralyze");eq(RulesRNG.snapshot().rolls,1)
    end)
    test("Pure power observer passes explicit identities despite opposite current direction",function()
        local b=fresh();b:setDirection("enemy");local before=RulesRNG.snapshot();local attacker,defender=b.attacker,b.defender
        local actual=b.effects.basePower;local calls=0
        b.effects.basePower=function(owner,move,power,a,d)calls=calls+1;eq(a,b.player);eq(d,b.enemy);return actual(owner,move,power,a,d)end
        eq(b:effectiveMovePower(moveData.tackle,b.player,b.enemy),50);eq(calls,1);eq(b.attacker,attacker);eq(b.defender,defender);sameRNG(before)
    end)
    for _,g in ipairs(contexts)do pcall(function()if g.machine:get("overworld")then g.machine:change("overworld")end end)end
    local current=GameSession.activeRNGSession();if current and current~=priorOwner then assert(current:deactivateRNG())end
    if priorOwner then assert(priorOwner:activateRNG())end
    RulesRNG.restore(saved);return report
end
