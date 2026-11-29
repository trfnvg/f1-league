// node tests/lights_out_timing.mjs
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

const script = fs.readFileSync(new URL('../league/static/league/lights-out.js', import.meta.url), 'utf8');
const timeOrigin = 1760000000000;
const bestKey = 'fastlap-lights-out-best-42';

function setup(legacyBest = null, seriesMode = false) {
  let clock = 1000;
  let nextFrame = 0;
  const frames = new Map();
  const store = new Map([['fastlap-lights-out-sound','off']]);
  if (legacyBest !== null) store.set(bestKey, legacyBest);
  const node = () => ({
    dataset: {}, handlers: {}, hidden: true,
    addEventListener(name, handler) { this.handlers[name] = handler; },
    setAttribute() {},
    removeAttribute() {},
    classList: {toggle() {}},
  });
  const els = Object.fromEntries(['action','status','hint','audio','best','result','time'].map(id => [id,node()]));
  if (seriesMode) {
    els['series-progress'] = node();
    els['series-index'] = node();
    els['series-average'] = {...node(), textContent:'—'};
  }
  const lamps = Array.from({length:5}, () => ({classList:{toggle(){}}}));
  const slots = seriesMode ? Array.from({length:5}, (_, index) => {
    const time = {...node(), textContent:'—'};
    const note = node();
    return {...node(), time, note, dataset:{state:index === 0 ? 'next' : 'empty'},
      querySelector: selector => selector === '[data-slot-time]' ? time : note};
  }) : [];
  const game = {...node(), dataset: {playerId:'42',state:'ready'},
    querySelector: selector => els[selector.slice(6,-1)], querySelectorAll: selector => selector === '[data-lamp]' ? lamps : slots};
  if (seriesMode) Object.assign(game.dataset, {seriesNumber:'1',seriesLimit:'5',seriesUsed:'0',seriesCompleted:'0',seriesWait:'0'});
  const document = {...node(), querySelector: () => game};
  vm.runInNewContext(script, {
    document, performance:{now: () => clock,timeOrigin},
    localStorage:{getItem: k => store.get(k) ?? null,setItem: (k,v) => store.set(k,String(v))},
    requestAnimationFrame: fn => { frames.set(++nextFrame,fn); return nextFrame; },
    cancelAnimationFrame: id => frames.delete(id),
    clearTimeout,
    Math: Object.assign(Object.create(Math),{random: () => 0}),
  });

  const key = (timeStamp = clock, overrides = {}) => document.handlers.keydown({
    code:'Space', target:els.action,timeStamp,preventDefault(){}, ...overrides,
  });
  const touch = (timeStamp = clock) => els.action.handlers.pointerdown({
    timeStamp,isPrimary:true,button:0,pointerType:'touch',pointerId:7,
  });
  const advanceFrame = ms => {
    clock += ms;
    const queued = [...frames.values()];
    frames.clear();
    queued.forEach(fn => fn());
  };
  function start() {
    key();
    assert.equal(game.dataset.state,'countdown');
    advanceFrame(300);
    for (let n=0; n<4; n++) advanceFrame(1000);
    advanceFrame(450);
    assert.equal(game.dataset.state,'go');
    return clock;
  }
  return {
    start, key, touch, advanceFrame, els, store, slots,
    phase: () => game.dataset.state,
    advance: ms => { clock += ms; },
  };
}

for (const early of [-5, -.01]) {
  const state = setup('1');
  assert.equal(state.els.best.textContent,'1 мс');
  const go = state.start();
  state.advance(180); // A delayed event must be judged at input time, not dispatch time.
  state.key(go+early);
  assert.equal(state.phase(),'false-start',`accepted anticipation at ${early} ms`);
  assert.equal(state.els.result.hidden,true);
  assert.equal(state.store.get(bestKey),'1');
}

for (const [ms,display] of [[0,'0'],[.00001,'0,00001'],[.00002,'0,00002'],[.02,'0,02'],[1,'1'],[10,'10'],[183.4,'183,4'],[57.6123456,'57,61235']]) {
  const state = setup();
  assert.equal(state.els.best.textContent,'—');
  const go = state.start();
  state.advance(240);
  state.touch(go+ms);
  assert.equal(state.phase(),'result');
  assert.equal(state.els.time.textContent,display);
  assert.equal(state.els.best.textContent,display+' мс');
  assert.equal(setup(state.store.get(bestKey)).els.best.textContent,display+' мс');
}

const zero = setup('0');
assert.equal(zero.els.best.textContent,'0 мс');
const zeroSignal = zero.start();
zero.advance(4);
zero.key(zeroSignal+4);
assert.equal(zero.store.get(bestKey),'0'); // A measured zero isn't an empty record.

const normal = setup('250');
assert.equal(normal.els.best.textContent,'250 мс');
const signal = normal.start();
normal.advance(360);
normal.key(timeOrigin + signal + 184.625);
assert.equal(normal.phase(),'result');
assert.equal(normal.els.time.textContent,'184,625');
assert.equal(normal.store.get(bestKey),'184.625');

const close = setup('183.40002');
assert.equal(close.els.best.textContent,'183,40002 мс');
const closeSignal = close.start();
close.advance(190);
close.key(closeSignal+183.40001);
assert.equal(close.els.best.textContent,'183,40001 мс');
assert.equal(close.store.get(bestKey),'183.40001');
const tiedSignal = close.start();
close.advance(190);
close.key(tiedSignal+183.400008); // Both display 183.40001 ms, so this is not a new record.
assert.match(close.els.status.textContent,/^Твоя реакция/);

const timeout = setup();
timeout.start();
timeout.advanceFrame(10000);
assert.equal(timeout.phase(),'expired');
assert.equal(timeout.store.has(bestKey),false);

const series = setup('1', true);
assert.equal(series.els.best.textContent,'—');
for (let turn=1; turn<=5; turn++) {
  const go = series.start();
  assert.equal(series.slots[turn-1].dataset.state,'active');
  assert.equal(series.slots[turn-1].time.textContent,'…');
  series.advance(250);
  series.key(go + (turn === 2 ? -.01 : 200));
  assert.equal(series.els['series-progress'].textContent,`${turn} / 5`);
  if (turn === 2) {
    assert.equal(series.phase(),'false-start');
    assert.equal(series.els.time.textContent,'1000');
    assert.equal(series.slots[turn-1].dataset.state,'penalty');
    assert.equal(series.slots[turn-1].note.textContent,'Штраф');
  }
}
assert.equal(series.phase(),'complete');
assert.equal(series.els.action.textContent,'Новая серия');
assert.equal(series.els.best.textContent,'360 мс');
assert.equal(series.els['series-average'].textContent,'360 мс');
assert.deepEqual(series.slots.map(slot => slot.time.textContent),['200','1000','200','200','200']);
assert.equal(series.store.get(bestKey),'1'); // A practice series never overwrites a standalone record.
let nextGo = series.start();
assert.equal(series.els['series-index'].textContent,2);
assert.equal(series.els['series-progress'].textContent,'0 / 5');
assert.equal(series.els['series-average'].textContent,'—');
assert.equal(series.els.best.textContent,'360 мс');
for (let turn=1; turn<=5; turn++) {
  series.advance(550);
  series.key(nextGo + 500);
  if (turn < 5) nextGo = series.start();
}
assert.equal(series.els['series-average'].textContent,'500 мс');
assert.equal(series.els.best.textContent,'360 мс');

const restart = setup(null, true);
const firstGo = restart.start();
restart.advance(200);
restart.key(firstGo + 200);
assert.equal(restart.els['series-progress'].textContent,'1 / 5');
restart.key(undefined, {code:'KeyR',key:'r'});
assert.equal(restart.phase(),'countdown');
assert.equal(restart.els['series-index'].textContent,2);
assert.equal(restart.els['series-progress'].textContent,'0 / 5');
assert.deepEqual(restart.slots.map(slot => slot.time.textContent),['…','—','—','—','—']);
restart.key(undefined, {code:'KeyR',key:'к',repeat:true});
restart.key(undefined, {code:'KeyR',key:'r',ctrlKey:true});
assert.equal(restart.els['series-index'].textContent,2);
restart.key(undefined, {code:'',key:'к'});
assert.equal(restart.phase(),'countdown');
assert.equal(restart.els['series-index'].textContent,3);

console.log('Lights Out: sub-ms timing, timeouts, repeatable series, best average and R/К restarts OK');
