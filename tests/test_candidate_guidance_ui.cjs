const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const source = fs.readFileSync(path.join(__dirname, '..', 'portal', 'portal.js'), 'utf8');
const functions = source.slice(source.indexOf('function missingCandidateFields()'), source.indexOf('function focusCandidateField('));
const wrappers = [
  { dataset: { field: '姓名' }, hidden: false, querySelector: () => ({ value: '已填写' }) },
  { dataset: { field: '意向岗位' }, hidden: false, querySelector: () => ({ value: '' }) },
  { dataset: { field: '意向base地' }, hidden: false, querySelector: () => ({ value: '' }) },
];
const dialog = {
  open: false, returnValue: '', listeners: [],
  showModal() { this.open = true; },
  addEventListener(event, callback) { if (event === 'close') this.listeners.push(callback); },
  close(value = '') { this.open = false; this.returnValue = value; this.listeners.splice(0).forEach(callback => callback()); },
};
const list = { items: [], replaceChildren(...items) { this.items = items; } };
const go = { dataset: {} };
const elements = { candidateFields: { querySelectorAll: () => wrappers }, candidateMissingList: list,
  candidateMissingGo: go, candidateMissingDialog: { showModal() { this.open = true; } }, candidateConsentDialog: dialog };
const context = vm.createContext({
  $: id => elements[id],
  data: { me: { schema: [
    { name: '姓名', required: true, type: 1 },
    { name: '意向岗位', required: true, type: 1 },
    { name: '意向base地', required: true, type: 1 },
  ] } },
  node: (_tag, _className, value) => ({ textContent: value }),
  candidateFieldHasValue: (_field, wrapper) => Boolean(wrapper?.querySelector().value),
});
vm.runInContext(functions, context);
vm.runInContext('showCandidateMissingDialog()', context);
assert.deepEqual(list.items.map(item => item.textContent), ['意向岗位', '意向base地']);
assert.equal(go.dataset.field, '意向岗位');
assert.equal(elements.candidateMissingDialog.open, true);

(async () => {
  const accepted = vm.runInContext('confirmRecommendationStart()', context);
  dialog.close('on');
  assert.equal(await accepted, true);
  const declined = vm.runInContext('confirmRecommendationStart()', context);
  dialog.close('off');
  assert.equal(await declined, false);
})().catch(error => { console.error(error); process.exitCode = 1; });
