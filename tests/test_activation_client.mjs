import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

const source = fs.readFileSync(new URL('../octoprint_crealitycloud/static/js/crealitycloud.js', import.meta.url), 'utf8');
function fixture() {
  const posts = [], alerts = [], nodes = new Map();
  const ctx = {
    PLUGIN_BASEURL: '/octoprint/plugin/', OCTOPRINT_VIEWMODELS: [], window: {},
    alert: message => alerts.push(message),
    ko: { observable: initial => { let value = initial; return (...args) => args.length ? (value = args[0]) : value; } },
    document: { getElementById: id => { if (!nodes.has(id)) nodes.set(id, { value: '', addEventListener() {} }); return nodes.get(id); } },
    $: input => { if (typeof input === 'function') input(); return { val() {} }; },
    OctoPrint: { postJson: (url, body) => {
      const request = { url, body }; posts.push(request);
      const chain = { done: callback => { request.done = callback; return chain; }, fail: callback => { request.fail = callback; return chain; } }; return chain;
    } }
  };
  ctx.$.ajax = options => { assert.equal(options.type, 'GET', 'POST must use the CSRF-aware OctoPrint client'); };
  vm.createContext(ctx); vm.runInContext(source, ctx);
  const model = new ctx.OCTOPRINT_VIEWMODELS[0].construct([{}]);
  return { model, posts, alerts };
}
test('activation uses the OctoPrint client and a prefix-safe path', () => {
  const f = fixture(); f.model.submitToken(' test-only-token ');
  assert.equal(f.posts.length, 1);
  assert.equal(f.posts[0].url, 'plugin/crealitycloud/get_token');
  assert.equal(f.posts[0].body.token, 'test-only-token');
  f.posts[0].done({ code: 0 });
  assert.equal(f.model.isAcitived(), true);
});
test('activation retains empty-token and HTTP error handling', () => {
  const f = fixture(); f.model.submitToken('  ');
  assert.equal(f.posts.length, 0); assert.equal(f.alerts.length, 1);
  f.model.submitToken('test-only-token'); f.posts[0].fail({ status: 403 });
  assert.match(f.alerts[1], /activation request failed/);
});
test('a rejected cloud activation does not mark the device activated', () => {
  const f = fixture(); f.model.submitToken('test-only-token'); f.posts[0].done({ code: -1, message: 'Rejected' });
  assert.equal(f.model.isAcitived(), false); assert.match(f.alerts[0], /Rejected/);
});
