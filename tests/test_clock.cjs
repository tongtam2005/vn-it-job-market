// Run the actual banner script against a tiny DOM at Vietnam day/night boundaries.
const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const path = require('node:path');
const source = fs.readFileSync(path.join(__dirname, '../dashboard/design_system.py'), 'utf8');
const script = source.match(/<script>([\s\S]*?)<\/script>/)[1];
for (const [iso, period, time] of [
  ['2026-11-01T22:59:59Z','night','05:59:59'],
  ['2026-11-01T23:00:00Z','day','06:00:00'],
  ['2026-11-01T10:59:59Z','day','17:59:59'],
  ['2026-11-01T11:00:00Z','night','18:00:00'],
  ['2026-11-01T17:00:00Z','night','00:00:00']
]) {
  const fields = Object.fromEntries(['time','.bi-clock-date','.bi-clock-icon','.bi-clock-period'].map(k=>[k,{}]));
  const root = {isConnected:true,dataset:{},querySelector:selector=>fields[selector]};
  let callback, cleared = [];
  class FixedDate extends Date { constructor(){ super(iso); } }
  const context = {document:{getElementById:()=>root},window:{__vnJobClockTimer:8},Intl,Date:FixedDate,
    setInterval(fn, ms){ assert.equal(ms,1000); callback=fn; return 9; },clearInterval(id){cleared.push(id);}};
  vm.runInNewContext(script,context);
  assert.equal(root.dataset.period,period);
  assert.equal(fields.time.textContent,time);
  assert.ok(cleared.includes(8));
  root.isConnected=false; callback(); assert.ok(cleared.includes(9));
}
console.log('VIETNAM_CLOCK_BOUNDARIES_AND_TIMER_CLEANUP_PASS');
