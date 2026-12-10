const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const source = fs.readFileSync(path.join(__dirname, '..', 'portal', 'portal.js'), 'utf8');
const behavior = source.slice(source.indexOf('const jobParse ='), source.indexOf('function node('));
const controls = Object.fromEntries(['jobTitle', 'jobWorkLocation', 'jobAttendanceMode', 'jobMinDays', 'jobLatestArrivalDate'].map(id => [id, { value: '' }]));
const categories = ['日常实习', '可转正', '校招', '社职'].map(value => ({ value, checked: false }));
const bar = { setAttribute() {}, classList: { toggle() {} } };
const elements = { ...controls, jobBody: { value: '岗位说明' }, jobAutoParse: { checked: true },
  jobDialog: { open: true }, jobParseStatus: { textContent: '', parentElement: bar } };
let pending;
let timer;
let requiredChecks = 0;
const context = vm.createContext({
  $: id => elements[id], api: '/api/alumni', data: { sessionExpired: false },
  document: { querySelectorAll: () => categories },
  updateJobRequiredStates: () => { requiredChecks++; },
  setTimeout: fn => { timer = fn; return 1; }, clearTimeout: () => { timer = null; },
  AbortController, fetch: () => new Promise(resolve => { pending = resolve; }),
});
vm.runInContext(behavior, context);

vm.runInContext('applyParsedJob({ title: "产品经理", work_location: "北京", job_categories: ["日常实习"] })', context);
assert.equal(controls.jobTitle.value, '产品经理');
assert.equal(categories[0].checked, true);
vm.runInContext('jobParse.manual.add("jobTitle"); jobParse.manual.add("jobCategory")', context);
vm.runInContext('applyParsedJob({ title: "运营", work_location: "上海", job_categories: ["校招"] })', context);
assert.equal(controls.jobTitle.value, '产品经理');
assert.equal(controls.jobWorkLocation.value, '上海');
assert.equal(categories[0].checked, true);
assert.ok(requiredChecks >= 2);

vm.runInContext('scheduleJobParse()', context);
assert.ok(timer);
assert.equal(elements.jobParseStatus.textContent, '等待停止输入…');
const request = timer();
assert.equal(elements.jobParseStatus.textContent, '正在解析…');
vm.runInContext('cancelJobParse()', context);
pending({ ok: true, json: async () => ({ fields: { work_location: '深圳' } }) });
request.then(() => {
  assert.equal(controls.jobWorkLocation.value, '上海');
  assert.equal(timer, null);
});
