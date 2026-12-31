/* Screens, navigation and the guided walkthrough. Data and rules live in model.js. */
const $ = id => document.getElementById(id);
const e = v => String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const pc = n => `${round2(Number(n) || 0)}%`;
let D = {};            // unsaved field values on the current screen, by field id
let B = null;          // questionnaire builder working copy
let errs = {};         // validation messages, by field id
let view = 'dashboard', arg = '', pre = {}, filter = '', find = '', dirty = false, timer = 0;

/* ---------- small pieces ---------- */
const TONE = { Assigned: '', 'In Progress': 'b-amb', Submitted: 'b-blu', 'Under Review': 'b-blu', Returned: 'b-red', Approved: 'b-grn', Assessed: 'b-grn', Completed: 'b-grn', High: 'b-red', Medium: 'b-amb', Low: 'b-grn', Overdue: 'b-red', 'Due soon': 'b-amb' };
const badge = s => `<span class="badge ${TONE[s] || ''}">${e(s)}</span>`;
const tierBadge = t => t ? `<span class="badge ${TONE[t]}">${t} risk</span>` : '';
const btn = (act, label, data = {}, cls = '') => `<button type="button" class="${cls}" data-act="${act}" ${Object.entries(data).map(([k, v]) => `data-${k}="${e(v)}"`).join(' ')}>${e(label)}</button>`;
const go = (to, label, cls = '') => btn('go', label, { to }, cls);
const val = (id, saved = '') => id in D ? D[id] : saved ?? '';
const err = id => errs[id] ? `<span class="err" id="e-${id}">${e(errs[id])}</span>` : '';
const field = (id, label, html) => `<label class="f ${errs[id] ? 'bad' : ''}" for="${id}"><span>${label}</span>${html}${err(id)}</label>`;
const input = (id, label, saved, attrs = '') => field(id, label, `<input id="${id}" value="${e(val(id, saved))}" ${attrs}>`);
const area = (id, label, saved, attrs = '') => field(id, label, `<textarea id="${id}" ${attrs}>${e(val(id, saved))}</textarea>`);
const select = (id, label, saved, opts, blank, attrs = '') => field(id, label, `<select id="${id}" ${attrs}>${blank ? `<option value="">${blank}</option>` : ''}${opts.map(([v, t]) => `<option value="${e(v)}" ${String(val(id, saved)) === String(v) ? 'selected' : ''}>${e(t)}</option>`).join('')}</select>`);
const head = (title, text, right = '') => `<div class="head"><div><h1>${e(title)}</h1><p>${text}</p></div><div class="row">${right}</div></div>`;
const table = (cols, rows, empty) => rows.length ? `<table class="stack"><thead><tr>${cols.map(c => `<th>${c}</th>`).join('')}</tr></thead><tbody>${rows.map(r => `<tr>${r.map(c => `<td>${c}</td>`).join('')}</tr>`).join('')}</tbody></table>` : `<p class="note plain">${empty}</p>`;
const tplName = t => `${e(t.name)} v${t.version}`;
const isRole = (...r) => r.includes(me().role);
const seesRisk = () => !isRole('Risk Submitter');

function toast(msg, bad) {
  clearTimeout(timer); $('toast').className = bad ? 'bad' : ''; $('toast').style.bottom = `${$('coach').offsetHeight + 16}px`; $('toast').textContent = msg;
  timer = setTimeout(() => { $('toast').textContent = ''; }, bad ? 7000 : 4500);
}
function ask(title, body, yes, fn, cls = 'pri') {
  $('dlg').innerHTML = `<h2 id="dlg-t">${e(title)}</h2><p>${body}</p><div class="row"><button type="button" class="${cls}" id="dlg-y">${e(yes)}</button><button type="button" id="dlg-n">Go back</button></div>`;
  $('dlg-y').onclick = () => { $('dlg').close(); fn(); };
  $('dlg-n').onclick = () => $('dlg').close();
  $('dlg').showModal();
}

/* ---------- navigation ---------- */
const PAGES = {
  dashboard: ['Dashboard', ROLES], parties: ['Third parties', ['Risk Manager', 'Admin']], templates: ['Questionnaires', ['Risk Manager', 'Admin']],
  assignments: ['Assignments', ['Risk Manager', 'Admin']], mitigations: ['Mitigation', ['Risk Reviewer', 'Admin']], reassessments: ['Reassessments', ['Risk Manager', 'Admin']],
  workflow: ['Workflow', ROLES], users: ['Users', ['Admin']], walkthrough: ['Guided walkthrough', ROLES], verification: ['Project verification', ROLES],
  signin: ['', ROLES], builder: ['', ['Risk Manager', 'Admin']], record: ['', ROLES], respond: ['', ['Risk Submitter', 'Risk Manager', 'Admin']], review: ['', ['Risk Reviewer', 'Admin']]
};
const PARENT = { builder: 'templates', record: 'workflow', respond: 'dashboard', review: 'dashboard' };

function open(to, opts = {}) {
  if (dirty && !opts.force) return ask('Leave without saving?', 'Your changes on this screen have not been saved.', 'Leave without saving', () => { dirty = false; open(to, opts); }, 'danger');
  const cut = to.indexOf('-');
  view = cut < 0 ? to : to.slice(0, cut); arg = cut < 0 ? '' : to.slice(cut + 1);
  if (!PAGES[view]) { view = 'dashboard'; arg = ''; }
  D = {}; errs = {}; B = null; dirty = false; pre = opts.pre || {};
  if (view === 'builder') {
    const t = arg === 'new' ? { name: '', desc: '', version: 1, medium: 40, high: 70, sections: [blankSection()] } : tpl(arg);
    B = t ? clone(t) : null;
  }
  if (view === 'respond' && Number(arg) === S.demoId && S.userId === inst(arg)?.uid && inst(arg).status === 'In Progress') S.flags.reopened = true;
  if (view === 'reassessments' && inst(S.demoId)?.status === 'Completed') S.flags.sawSchedule = true;
  const hash = arg ? `${view}-${arg}` : view;
  if (location.hash.slice(1) !== hash) location.hash = hash;
  save(); render(); $('main').scrollTop = 0;
  if (opts.focus !== false) $('main').focus();
}
function signIn(id) {
  S.userId = Number(id);
  if (!S.flags.roles.includes(me().role)) S.flags.roles.push(me().role);
}
const blankOption = (text = '', score = '') => ({ id: nid('x'), text, score });
const blankQuestion = () => ({ id: nid('x'), type: 'radio', text: '', weight: '', required: true, options: [blankOption('Yes', 0), blankOption('No', 100)] });
const blankSection = () => ({ id: nid('x'), name: '', desc: '', weight: '', questions: [blankQuestion()] });

/* ---------- next action for a record, by role ---------- */
function nextAction(i, slim = true) {
  const c = 'pri' + (slim ? ' slim' : ''), plain = slim ? 'slim' : '';
  const r = me().role, s = i.status;
  if (r === 'Risk Submitter') {
    const l = { Assigned: 'Start questionnaire', 'In Progress': 'Continue draft', Returned: 'Correct answers' }[s];
    return go(`respond-${i.id}`, l || 'View answers', l ? c : plain);
  }
  if (r === 'Risk Reviewer') {
    if (s === 'Submitted') return btn('startReview', 'Start review', { id: i.id }, c);
    const l = { 'Under Review': 'Continue review', Approved: 'Assess risk', Assessed: 'Manage mitigation' }[s];
    return go(`review-${i.id}`, l || 'View review', l ? c : plain);
  }
  if (r === 'Risk Manager' && s === 'Assessed') return btn('complete', 'Mark lifecycle Completed', { id: i.id }, c);
  return go(r === 'Admin' && REVIEW_STAGES.includes(s) ? `review-${i.id}` : `respond-${i.id}`, 'View answers', plain);
}
const waitingOnMe = i => ({ 'Risk Submitter': EDITABLE, 'Risk Reviewer': ['Submitted', 'Under Review', 'Approved'], 'Risk Manager': ['Assessed'] }[me().role] || []).includes(i.status);

/* ---------- screens ---------- */
const V = {
  signin() {
    const active = S.users.filter(u => u.active);
    return head('Choose a demo account', 'This simulates signing in. There is no password and no real authentication. Every account is fictional sample data.')
      + `<div class="who">${active.map(u => `<button type="button" data-act="signin" data-id="${u.id}"><strong>${e(u.role)}</strong><span>${e(u.name)}</span><span class="mute sm">${e(u.email)}</span></button>`).join('')}</div>
      <section><h2>What each role can do</h2>${table(['Role', 'Access in this proof of concept'], [
        ['Admin', 'Manages users. Can view other records but not change them.'],
        ['Risk Manager', 'Builds questionnaires and scoring, assigns them, monitors workflow, completes the lifecycle and starts reassessments.'],
        ['Risk Submitter', 'Answers, submits and corrects only the questionnaires assigned to them.'],
        ['Risk Reviewer', 'Reviews from Submitted onward, comments, sends back, approves, assesses risk and manages mitigation.']].map(([a, b]) => [`<strong>${a}</strong>`, b]))}</section>`;
  },

  dashboard() {
    const list = visible(), r = me().role, count = s => list.filter(i => i.status === s).length, mine = list.filter(waitingOnMe).length;
    const intro = { 'Risk Submitter': 'Questionnaires assigned to you.', 'Risk Reviewer': 'Questionnaires that have been submitted for review.', 'Risk Manager': 'All questionnaires, their results and upcoming reassessments.', Admin: 'A read-only view of all questionnaires. You can make changes on the Users screen.' }[r];
    const stages = STATUSES.filter(s => r !== 'Risk Reviewer' || REVIEW_STAGES.includes(s));
    const alerts = openSchedules().map(alertOf), od = alerts.filter(a => a.level === 'Overdue').length, ds = alerts.filter(a => a.level === 'Due soon').length;
    let h = head(`${r} dashboard`, `${intro} ${r === 'Admin' ? '' : `<strong>${mine} ${mine === 1 ? 'needs' : 'need'} your action.</strong>`}`, r === 'Risk Manager' ? go('assignments', 'Assign questionnaire', 'pri') : r === 'Admin' ? go('users', 'Manage users', 'pri') : '');
    if (isRole('Risk Manager', 'Admin') && od + ds) h += `<div class="note ${od ? 'red' : 'amb'} row between"><span><strong>Reassessment alerts:</strong> ${[od && `${od} overdue`, ds && `${ds} due within ${DUE_SOON_DAYS} days`].filter(Boolean).join(', ')}.</span>${go('reassessments', 'View reassessments', 'slim')}</div>`;
    h += `<div class="strip" style="${stages.length < 8 ? 'grid-template-columns:repeat(auto-fit,minmax(130px,1fr))' : ''}" role="group" aria-label="Filter by status">${stages.map(s => `<button type="button" class="${count(s) ? '' : 'zero'}" data-act="filter" data-s="${s}" aria-pressed="${filter === s}"><b>${count(s)}</b>${s}</button>`).join('')}</div>`;
    h += `<div class="row between"><h2>Questionnaires</h2><div class="row"><input id="find" type="search" placeholder="Search records" aria-label="Search records" value="${e(find)}" style="width:220px">${filter ? btn('filter', `Clear "${filter}" filter`, { s: filter }, 'txt') : ''}</div></div><div id="recs">${recordTable()}</div>`;
    if (seesRisk()) {
      const tiers = ['High', 'Medium', 'Low'].map(t => [t, list.filter(i => i.assessment?.tier === t).length]), un = list.filter(i => !i.assessment).length;
      h += `<div class="two"><section><h2>Latest risk tiers</h2>${table(['Tier', 'Questionnaires'], [...tiers.map(([t, n]) => [badge(t), n]), ['Not assessed', un]])}</section>`;
      if (isRole('Risk Manager', 'Admin')) h += `<section><h2>Next reassessments</h2>${table(['Third party', 'Due', 'Alert'], openSchedules().slice(0, 5).map(x => [`<strong>${e(party(x.pid).name)}</strong>`, fmt(x.due), badge(alertOf(x).level)]), 'No reassessments are scheduled.')}</section>`;
      else { const m = S.mitigations.filter(x => x.status !== 'Completed'); h += `<section><h2>Open mitigation actions</h2>${table(['Action', 'Target date', 'Action status'], m.map(x => [`<strong>${e(x.desc)}</strong><br><span class="mute sm">${e(party(inst(x.iid).pid).name)}</span>`, fmt(x.due), badge(x.status)]), 'No open mitigation actions.')}</section>`; }
      h += '</div>';
    }
    return h;
  },

  parties() {
    const edit = isRole('Risk Manager');
    return head('Third parties', 'The external companies being assessed. All names are fictional sample data. Third parties do not sign in.')
      + table(['Third party', 'Category', 'Contact', 'Questionnaires', ''], S.parties.map(p => [`<strong>${e(p.name)}</strong>`, e(p.category || 'Not set'), `<span style="overflow-wrap:anywhere">${e(p.contact || 'Not set')}</span>`, S.instances.filter(i => i.pid === p.id).length, edit ? `<div class="act">${btn('delParty', 'Delete', { id: p.id }, 'slim')}</div>` : '']), 'No third parties yet.')
      + (edit ? `<section><h2>Add a third party</h2><div class="grid">${input('p-name', 'Name', '', 'maxlength="150"')}${input('p-cat', 'Category (optional)', '')}${input('p-contact', 'Contact (optional)', '')}</div><div class="bar">${btn('addParty', 'Add third party', {}, 'pri')}</div></section>` : '');
  },

  templates() {
    const edit = isRole('Risk Manager');
    return head('Questionnaires', 'Reusable templates with their questions, weights and risk tiers. A template locks once it has been assigned.', edit ? go('builder-new', 'New questionnaire', 'pri') : '')
      + table(['Template', 'Questions', 'Risk tiers', 'Status', ''], [...S.templates].reverse().map(t => {
        const n = S.instances.filter(i => i.tid === t.id).length;
        return [`<strong>${tplName(t)}</strong><br><span class="mute sm">${e(t.desc)}</span>`, `${questions(t).length} in ${t.sections.length} section${t.sections.length > 1 ? 's' : ''}`, `<span class="nowrap">Medium from ${t.medium}</span><br><span class="nowrap">High from ${t.high}</span>`, n ? `Locked, assigned ${n} time${n > 1 ? 's' : ''}` : 'Editable',
          `<div class="act">${go(`builder-${t.id}`, n || !edit ? 'View' : 'Configure', 'slim')}${edit && n ? btn('newVersion', 'New version', { id: t.id }, 'slim') : ''}${edit && !n ? btn('delTpl', 'Delete', { id: t.id }, 'slim') : ''}</div>`];
      }), 'No questionnaires yet.');
  },

  builder() {
    if (!B) return missing('questionnaire template');
    const used = B.id && templateUsed(B.id), lock = used || !isRole('Risk Manager'), st = total(B.sections);
    const list = Object.values(errs);
    const inp = (id, path, label, v, attrs = '') => field(id, label, `<input id="${id}" data-b="${path}" value="${e(v ?? '')}" ${attrs}>`);
    const pct = 'type="number" min="0" max="100" step="any" inputmode="decimal"';
    return head(B.id ? `${B.name || 'Untitled'} v${B.version}` : 'New questionnaire', 'Set the questions, then decide how much each one counts and how risky each answer is. 0 is no risk and 100 is the highest risk.', go('templates', 'All questionnaires'))
      + (used ? `<div class="note amb row between"><span><strong>This version is locked</strong> because it has been assigned. Existing answers stay tied to these questions.</span>${isRole('Risk Manager') ? btn('newVersion', 'Create new version', { id: B.id }, 'slim') : ''}</div>` : '')
      + (list.length ? `<div class="note red" role="alert"><h3>Fix ${list.length === 1 ? 'this problem' : 'these problems'} before saving</h3><ul>${list.map(m => `<li>${e(m)}</li>`).join('')}</ul></div>` : '')
      + `<fieldset ${lock ? 'disabled' : ''}><div class="grid" style="grid-template-columns:minmax(0,1fr)">${inp('b-name', 'name', 'Title', B.name, 'maxlength="150"')}${field('b-desc', 'Description', `<textarea id="b-desc" data-b="desc" style="min-height:70px">${e(B.desc)}</textarea>`)}</div>
      <section><h2>Risk tiers</h2><div class="grid" style="max-width:520px">${inp('b-medium', 'medium', 'Medium starts at', B.medium, pct)}${inp('b-high', 'high', 'High starts at', B.high, pct)}</div><div id="b-tier">${tierBar(B.medium, B.high)}</div></section>
      <section><div class="row between"><h2>Sections</h2><div class="row"><span id="tot-all">${totText('Section weights', st)}</span>${lock ? '' : btn('split', 'Split section weights evenly', { path: 'sections' }, 'slim')}</div></div>${err('b-total')}
      ${B.sections.map((s, si) => `<div class="sec"><header><div class="row between"><h3>Section ${si + 1}</h3>${lock ? '' : `<div class="row">${btn('move', 'Move up', { path: 'sections', n: si }, 'slim')}${btn('del', 'Remove section', { path: 'sections', n: si }, 'slim')}</div>`}</div>
        <div class="sg">${inp(`s-name-${s.id}`, `sections.${si}.name`, 'Section name', s.name)}${inp(`s-desc-${s.id}`, `sections.${si}.desc`, 'Description', s.desc)}${inp(`s-weight-${s.id}`, `sections.${si}.weight`, 'Weight %', s.weight, pct)}</div></header>
        ${s.questions.map((q, qi) => { const p = `sections.${si}.questions.${qi}`; return `<div class="qb"><div class="row between"><h3>Question ${qi + 1}</h3><div class="row"><label class="row sm"><input type="checkbox" id="q-req-${q.id}" data-b="${p}.required" ${q.required ? 'checked' : ''}>Required</label>${lock ? '' : btn('move', 'Move up', { path: `sections.${si}.questions`, n: qi }, 'slim') + btn('del', 'Remove', { path: `sections.${si}.questions`, n: qi }, 'slim')}</div></div>
          <div class="qg">${inp(`q-text-${q.id}`, `${p}.text`, 'Question', q.text)}${field(`q-type-${q.id}`, 'Response type', `<select id="q-type-${q.id}" data-b="${p}.type">${Object.entries(TYPES).map(([k, l]) => `<option value="${k}" ${q.type === k ? 'selected' : ''}>${l}</option>`).join('')}</select>`)}${inp(`q-weight-${q.id}`, `${p}.weight`, 'Weight %', q.weight, pct)}</div>
          ${isChoice(q) ? `<div class="f"><div class="og sm mute"><span>Answer option</span><span>Risk value</span></div>${q.options.map((o, oi) => `<div class="og"><input id="o-text-${o.id}" aria-label="Option ${oi + 1} text" data-b="${p}.options.${oi}.text" value="${e(o.text)}"><div><input id="o-score-${o.id}" class="${errs[`o-score-${o.id}`] ? 'bad' : ''}" aria-label="Option ${oi + 1} risk value" data-b="${p}.options.${oi}.score" value="${e(o.score ?? '')}" ${pct}></div>${lock ? '' : btn('del', 'Remove', { path: `${p}.options`, n: oi }, 'slim')}</div>`).join('')}${lock ? '' : `<div>${btn('addOption', 'Add option', { path: `${p}.options` }, 'slim')}</div>`}</div>` : '<p class="sm mute">The reviewer gives this answer a risk score from 0 to 100 during assessment.</p>'}</div>`; }).join('')}
        <div class="qb row between" style="display:flex"><span id="tot-${si}">${Number(s.weight) === 0 && s.weight !== '' ? 'This section is not scored' : totText('Question weights', total(s.questions))}</span>${lock ? '' : `<div class="row">${btn('split', 'Split evenly', { path: `sections.${si}.questions` }, 'slim')}${btn('addQuestion', 'Add question', { path: `sections.${si}.questions` }, 'slim')}</div>`}</div></div>`).join('')}
      ${lock ? '' : `<div class="bar">${btn('addSection', 'Add section')}</div>`}</section></fieldset>
      ${lock ? '' : `<div class="bar">${btn('saveTpl', 'Save questionnaire', {}, 'pri')}${go('templates', 'Cancel')}</div>`}`;
  },

  assignments() {
    const edit = isRole('Risk Manager'), re = pre.rid && byId(S.reassessments, pre.rid);
    const ready = S.templates.filter(t => !templateErrors(t).length);
    return head('Assignments', 'Assign a questionnaire about one third party to one Risk Submitter.')
      + (edit ? `${re ? `<div class="note"><strong>New reassessment for ${e(party(re.pid).name)}.</strong> The previous result was ${re.score}, ${re.tier} risk. Check the details and assign it.</div>` : ''}
        <div class="grid">${select('a-tid', 'Questionnaire template', pre.tid || '', [...ready].reverse().map(t => [t.id, `${t.name} v${t.version}`]), 'Choose a template')}
        ${select('a-pid', 'Third party', pre.pid || '', S.parties.map(p => [p.id, p.name]), 'Choose a third party')}
        ${select('a-uid', 'Risk Submitter', pre.uid || '', S.users.filter(u => u.role === 'Risk Submitter' && u.active).map(u => [u.id, u.name]), 'Choose a submitter')}
        ${input('a-due', 'Due date', addDays(today(), 14), 'type="date"')}</div><div class="bar">${btn('assign', 'Assign questionnaire', {}, 'pri')}</div>` : '')
      + `<section><h2>Current assignments</h2>${table(['Record', 'Submitter', 'Due', 'Status', ''], visible().map(i => [recName(i), e(user(i.uid).name), dueCell(i), badge(i.status), `<div class="act">${edit && i.status === 'Assigned' ? btn('cancelAssign', 'Cancel assignment', { id: i.id }, 'slim') : go(`record-${i.id}`, 'View progress', 'slim')}</div>`]), 'Nothing has been assigned yet.')}</section>`;
  },

  respond() {
    const i = inst(arg);
    if (!i) return missing('questionnaire');
    if (!canSee(i)) return denied('This questionnaire is assigned to another submitter. Risk Submitters can open only their own records.');
    const t = tpl(i.tid), edit = i.uid === S.userId && isRole('Risk Submitter') && EDITABLE.includes(i.status), back = lastReturn(i), returned = i.status === 'Returned';
    const n = questions(t), done = n.filter(q => answered(i.answers[q.id])).length;
    return head(t.name, `${e(party(i.pid).name)}. ${e(t.desc)}`, go('dashboard', 'Back to dashboard'))
      + facts(i)
      + (returned ? `<div class="note amb"><h2>Returned for corrections</h2><p>${e(back.reason)}</p><p class="sm">${e(user(back.decidedBy).name)}, ${fmt(back.decided)}. Comments are shown next to the questions below.</p></div>` : '')
      + (edit && i.saved && !returned ? `<div class="note grn">Draft saved ${fmt(i.saved)}. ${done} of ${n.length} questions answered.</div>` : '')
      + (!edit ? `<div class="note plain">${i.uid === S.userId ? 'These answers are read-only. They can be changed only if a reviewer returns them.' : 'You are viewing these answers read-only.'}</div>` : '')
      + t.sections.map(s => `<section><h2>${e(s.name)}</h2><p class="mute">${e(s.desc)}</p>${s.questions.map(q => {
        const id = `ans-${q.id}`, v = i.answers[q.id], c = REVIEW_STAGES.includes(i.status) && back?.comments[q.id];
        const label = `${e(q.text)} <span class="req">${q.required ? 'Required' : 'Optional'}</span>`;
        let body;
        if (!edit) body = `<div class="t">${label}</div><div class="ans">${e(answerText(q, v)) || '<span class="mute">No answer</span>'}</div>`;
        else if (q.type === 'radio') body = `<fieldset class="opts" id="${id}" tabindex="-1"><legend class="t" style="margin-bottom:10px">${label}</legend>${q.options.map(o => `<label class="opt"><input type="radio" name="${id}" value="${o.id}" ${String(val(id, v)) === String(o.id) ? 'checked' : ''}>${e(o.text)}</label>`).join('')}</fieldset>${err(id)}`;
        else if (q.type === 'select') body = select(id, label, v, q.options.map(o => [o.id, o.text]), 'Choose an answer');
        else if (q.type === 'text') body = input(id, label, v);
        else body = area(id, label, v);
        return `<div class="q">${body}${c ? `<div class="fb"><strong>${returned ? 'Reviewer comment' : `Reviewer comment, cycle ${back.cycle}`}</strong>${e(c)}</div>` : ''}</div>`;
      }).join('')}</section>`).join('')
      + (edit ? `<div class="bar">${btn('submit', returned ? 'Resubmit questionnaire' : 'Submit questionnaire', { id: i.id }, 'pri')}${btn('draft', returned ? 'Save corrections' : 'Save draft', { id: i.id })}<span class="mute sm" id="unsaved">${dirty ? 'You have unsaved changes.' : ''}</span></div>` : '')
      + cycles(i, returned);
  },

  review() {
    const i = inst(arg);
    if (!i) return missing('questionnaire');
    if (!REVIEW_STAGES.includes(i.status)) return denied('This questionnaire has not been submitted yet, so it can\'t be reviewed.');
    const t = tpl(i.tid), rev = isRole('Risk Reviewer'), open = i.status === 'Under Review' && rev, r = currentReview(i), prev = i.reviews.filter(x => x.status === 'Returned');
    const last = prev[prev.length - 1];
    let h = head(party(i.pid).name, `${tplName(t)}. Submitted by ${e(user(i.uid).name)}.`, go(`record-${i.id}`, 'Workflow history') + go('dashboard', 'Back to dashboard')) + facts(i);
    if (!rev) h += '<div class="note plain">Admin access to reviews is read-only.</div>';
    if (i.status === 'Submitted') h += `<div class="note row between"><span><strong>Ready for review${prev.length ? `, cycle ${i.reviews.length + 1}` : ''}.</strong> Starting the review moves it to Under Review.</span>${rev ? btn('startReview', 'Start review', { id: i.id }, 'pri slim') : ''}</div>`;
    if (i.status === 'Returned') h += `<div class="note amb"><h3>Waiting for corrections</h3><p>${e(last.reason)}</p></div>`;
    if (['Approved', 'Assessed', 'Completed'].includes(i.status)) h += assessment(i, rev) + mitigation(i, rev);
    h += t.sections.map(s => `<section><h2>${e(s.name)}</h2>${s.questions.map(q => {
      const now = answerText(q, i.answers[q.id]), before = last && last.answers ? answerText(q, last.answers[q.id]) : now;
      const showNow = i.status !== 'Returned' && now !== before, old = prev.filter(x => x !== r && x.comments[q.id]);
      const shown = i.status === 'Returned' ? before : now;
      return `<div class="q qr"><div class="t">${e(q.text)} <span class="req">${TYPES[q.type]}, ${q.required ? 'required' : 'optional'}</span></div><div class="f"><div class="ans">${e(shown) || '<span class="mute">No answer</span>'}</div>${showNow ? `<p class="sm"><strong>Changed since cycle ${last.cycle}.</strong> <span class="mute">Before: ${e(before) || 'No answer'}</span></p>` : ''}</div>
      <div class="f">${old.map(x => `<div class="fb"><strong>Cycle ${x.cycle} comment, ${e(user(x.reviewer).name)}</strong>${e(x.comments[q.id])}</div>`).join('')}
      ${open ? area(`rc-${q.id}`, 'Comment on this answer', r.comments[q.id], 'style="min-height:70px"') : r?.comments[q.id] ? `<div class="fb"><strong>Cycle ${r.cycle} comment, ${e(user(r.reviewer).name)}</strong>${e(r.comments[q.id])}</div>` : old.length ? '' : '<span class="mute sm">No comment</span>'}</div></div>`;
    }).join('')}</section>`).join('');
    if (open) h += `<div class="bar">${btn('comments', 'Save comments', { id: i.id })}<span class="mute sm" id="unsaved"></span></div>
      <section><h2>Decision</h2><p class="mute">Risk assessment opens after approval.</p><div class="two" style="margin-top:14px"><div class="f">${area('rv-reason', 'Send-back reason', '')}<div>${btn('sendBack', 'Send back for corrections', { id: i.id }, 'danger')}</div></div><div class="f"><span class="lab">Accept these answers</span><p class="mute">The answers become final and ready to score.</p><div>${btn('approve', 'Approve questionnaire', { id: i.id }, 'pri')}</div></div></div></section>`;
    return h + cycles(i);
  },

  mitigations() {
    return head('Mitigation', 'Follow-up actions from assessed questionnaires. An action\'s own status is separate from the questionnaire lifecycle.')
      + table(['Action', 'Owner', 'Target date', 'Action status', 'Questionnaire lifecycle', ''], [...S.mitigations].reverse().map(m => { const i = inst(m.iid); return [`<strong>${e(m.desc)}</strong><br><span class="mute sm">${e(party(i.pid).name)}, questionnaire #${i.id}</span>`, e(m.owner), `${fmt(m.due)}${m.status !== 'Completed' && m.due < today() ? '<br><span class="err">Past target</span>' : ''}`, badge(m.status), badge(i.status), `<div class="act">${advance(m)}${go(`review-${i.id}`, 'Open record', 'slim')}</div>`]; }), 'No mitigation actions yet. Add one from an assessed questionnaire.');
  },

  workflow() {
    return head('Workflow', 'Where each questionnaire is, and what happens next. Status changes only through the action for that step.')
      + table(['Record', 'Progress', 'Status', 'Due', ''], visible().map(i => [recName(i), track(i, true), badge(i.status), dueCell(i), `<div class="act">${nextAction(i)}${go(`record-${i.id}`, 'History', 'slim')}</div>`]), 'No questionnaires to show for your role.');
  },

  record() {
    const i = inst(arg);
    if (!i) return missing('questionnaire');
    if (!canSee(i)) return denied('Your role can\'t open this record at its current stage.');
    const who = { Assigned: 'the submitter to save a draft or submit', 'In Progress': 'the submitter to submit', Submitted: 'a reviewer to start the review', 'Under Review': 'a reviewer to approve or send back', Returned: 'the submitter to correct and resubmit', Approved: 'a reviewer to assess the risk', Assessed: 'the Risk Manager to complete the lifecycle' }[i.status];
    const re = S.reassessments.find(r => r.iid === i.id);
    return head(party(i.pid).name, `${tplName(tpl(i.tid))}, questionnaire #${i.id}`, nextAction(i, false) + go('workflow', 'All workflow'))
      + track(i) + facts(i)
      + `<div class="note plain">${who ? `Waiting for ${who}.` : `Lifecycle completed ${fmt(i.completed)}.${re && isRole('Risk Manager', 'Admin') ? ` Reassessment was scheduled for ${fmt(re.due)}.` : ''}`}</div>`
      + `<section><h2>History</h2><ol class="time">${[...i.history].reverse().map(x => `<li><span class="mute">${fmt(x.at)}</span><div>${x.from ? `${x.from} to <strong>${x.to}</strong>` : `<strong>${x.to}</strong>`}, ${e(user(x.by).name)}${x.note && (seesRisk() || x.to !== 'Assessed') ? `<br><span class="mute">${e(x.note)}</span>` : ''}</div></li>`).join('')}</ol></section>` + cycles(i, true);
  },

  reassessments() {
    const edit = isRole('Risk Manager'), list = openSchedules(), closed = S.reassessments.filter(r => r.status !== 'Scheduled');
    return head('Reassessments', 'Created automatically when a questionnaire lifecycle is Completed. Alerts appear in this application only.')
      + `<div class="note amb"><strong>POC placeholder intervals pending client confirmation.</strong> High: 6 months. Medium: 12 months. Low: 24 months.</div>`
      + table(['Third party', 'Previous risk tier', 'Reassessment due', 'Alert status', ''], list.map(r => { const a = alertOf(r); return [`<strong>${e(party(r.pid).name)}</strong><br><span class="mute sm">From questionnaire #${r.iid}, completed ${fmt(r.created)}</span>`, `${badge(r.tier)}<br><span class="mute sm">Score ${r.score}</span>`, `<strong class="nowrap">${fmt(r.due)}</strong>`, `${badge(a.level)}<br><span class="mute sm">${a.msg}</span>`,
        `<div class="act">${r.next ? go(`record-${r.next}`, `In progress: #${r.next}`, 'slim') : edit ? btn('startRe', 'Initiate reassessment', { id: r.id }, 'pri slim') : ''}${edit ? btn('resched', 'Reschedule', { id: r.id }, 'slim') + btn('cancelRe', 'Cancel', { id: r.id }, 'slim') : ''}</div>`]; }), 'No reassessments are scheduled.')
      + (closed.length ? `<details><summary>Closed schedules (${closed.length})</summary>${table(['Third party', 'Was due', 'Outcome'], closed.map(r => [e(party(r.pid).name), fmt(r.due), `${r.status}${r.closed ? ` ${fmt(r.closed)}` : ''}`]))}</details>` : '');
  },

  users() {
    return head('Users', 'Add or remove sample accounts. New accounts appear in the demo role switcher. No password is collected.')
      + table(['Name', 'Email', 'Role', 'Status', ''], S.users.map(u => [`<strong>${e(u.name)}</strong>`, `<span style="overflow-wrap:anywhere">${e(u.email)}</span>`, u.role, u.active ? 'Active' : badge('Inactive'), u.id === S.userId ? '<div class="act mute sm">Current account</div>' : `<div class="act">${btn('toggleUser', u.active ? 'Remove' : 'Restore', { id: u.id }, 'slim')}</div>`]))
      + `<section><h2>Add a user</h2><div class="grid">${input('u-name', 'Name', '')}${input('u-email', 'Email', '', 'type="email"')}${select('u-role', 'Role', 'Risk Submitter', ROLES.map(r => [r, r]))}</div><div class="bar">${btn('addUser', 'Add user', {}, 'pri')}</div></section>`;
  },

  walkthrough() {
    const next = STEPS.find(s => !s.done());
    return head('Guided walkthrough', 'A ten-minute path through the full lifecycle, using Northwind Components. Do each step yourself, or let the demo do it for you.', btn('reset', 'Reset demo'))
      + `<div class="note plain"><strong>Expected result: 82, High risk.</strong> MFA 100 × 30% = 30. Privileged access 40 × 30% = 12. Disaster recovery 100 × 40% = 40.${S.historical ? '' : ' The fixed demo date is off, so the reassessment date follows today\'s date.'}</div>`
      + GROUPS.map(([m, title], g) => `<section><h2>Minutes ${m}: ${title}</h2><ol class="walk">${STEPS.filter(s => s.g === g).map(s => `<li><span class="tick ${s.done() ? 'y' : ''}">${s.done() ? '✓' : ''}</span><div><strong>${s.t}</strong><br><span class="mute sm">${s.who ? `${user(s.who).role}. ` : ''}${s.d}</span></div><div class="row">${s === next ? btn('coachGo', 'Show me', {}, 'slim') + btn('coachDo', 'Do it for me', {}, 'pri slim') : ''}</div></li>`).join('')}</ol></section>`).join('')
      + (S.flags.coach ? '' : `<div class="bar">${btn('coachOn', 'Show the walkthrough bar on every screen')}</div>`);
  },

  verification() {
    return head('Project verification', 'Historical results for the original project. They are not results for this interactive prototype, which has not been run through those tests.')
      + `<h2>Reported automated QA results, November 10, 2026</h2><div class="qa">${[[62, 'tests discovered'], [61, 'passed'], [1, 'skipped'], [0, 'failed']].map(([n, l]) => `<div><b>${n}</b>${l}</div>`).join('')}</div><p><strong>Result: OK (skipped=1).</strong> Most automated tests used temporary SQLite databases. The skipped test required a separate disposable MySQL database.</p>
      <section><h2>Manual end-to-end testing</h2><p style="max-width:70ch">Separate manual end-to-end UI testing on the integrated main branch using local MySQL was completed November 10, 2026. It verified the full lifecycle, score 82 High, mitigation status progression, and reassessment scheduled for May 10, 2027.</p></section>
      <section><h2>About the project</h2><dl class="kv" style="grid-template-columns:repeat(auto-fit,minmax(220px,1fr))"><div><dt>Client</dt><dd>Apotex / Dov Gardin</dd></div><div><dt>Course</dt><dd>BUDT 748 Industry Practicum, Fall 2026</dd></div><div><dt>Team</dt><dd>Rishika Methi, Ryan Jaikeran, Rohith Tappa, Dhvani Khatri, Tanvi Sawant</dd></div></dl></section>
      <section><h2>What is simulated here</h2>${table(['Area', 'Original project', 'This prototype'], [
        ['Application', 'Flask backend', 'Runs in this page. It is not connected to the original application.'],
        ['Storage', 'Relational database, tested on local MySQL', `Shared state saved in this browser only.${storageOk ? '' : ' Saving is blocked in this browser, so changes last until the page closes.'}`],
        ['Sign-in', 'Login with one role per user', 'A demo role switcher with no password.'],
        ['Data', 'Project records', 'Fictional third parties and accounts.'],
        ['Notifications', 'In-application alerts only', 'In-application alerts only. No email or SMS.']].map(r => [`<strong>${r[0]}</strong>`, r[1], r[2]]))}
      <p class="mute" style="margin-top:16px;max-width:70ch">This is a proof of concept. Its screens are not an exact copy of the original design or code. Authentication, permissions, persistence, validation and workflow controls in the original project are not a complete production security audit. Risk tiers and reassessment intervals still need client confirmation.</p></section>`;
  }
};

/* ---------- shared screen parts ---------- */
const recName = i => `<strong>${e(party(i.pid).name)}</strong><br><span class="mute sm">#${i.id} ${tplName(tpl(i.tid))}</span>`;
const dueCell = i => `<span class="nowrap">${fmt(i.due)}</span>${responseOverdue(i) ? '<br><span class="err">Response overdue</span>' : ''}`;
const missing = what => head('Not found', `That ${what} is no longer in the demo data.`, go('dashboard', 'Back to dashboard', 'pri'));
const denied = why => head('You don\'t have access', why, go('dashboard', 'Back to dashboard', 'pri'));
const totText = (label, n) => `<span class="tot ${near(n, 100) ? 'ok' : 'no'}">${label}: ${n}% of 100%</span>`;
function recordTable() {
  const f = find.trim().toLowerCase();
  const list = visible().filter(i => (!filter || i.status === filter) && (!f || `${party(i.pid).name} ${tpl(i.tid).name} ${user(i.uid).name} ${i.status} #${i.id}`.toLowerCase().includes(f)))
    .sort((a, b) => waitingOnMe(b) - waitingOnMe(a) || b.id - a.id);
  const sub = isRole('Risk Submitter');
  return table(['Record', ...(sub ? [] : ['Submitter']), 'Status', 'Due', ...(sub ? [] : ['Risk']), ''], list.map(i => [recName(i), ...(sub ? [] : [e(user(i.uid).name)]), badge(i.status), dueCell(i), ...(sub ? [] : [i.assessment ? `<strong>${i.assessment.score}</strong> ${badge(i.assessment.tier)}` : '<span class="mute">Not assessed</span>']), `<div class="act">${nextAction(i)}</div>`]),
    filter || f ? 'No records match. Clear the filter or search.' : 'No questionnaires to show for your role yet.');
}
function facts(i) {
  const a = i.assessment && seesRisk();
  return `<dl class="kv"><div><dt>Lifecycle status</dt><dd>${badge(i.status)}</dd></div><div><dt>Assigned</dt><dd>${fmt(i.assigned)}</dd></div><div><dt>Due</dt><dd>${dueCell(i)}</dd></div><div><dt>Submitted</dt><dd>${i.submitted ? fmt(i.submitted) : 'Not yet'}</dd></div><div><dt>Submitter</dt><dd>${e(user(i.uid).name)}</dd></div>${a ? `<div><dt>Risk result</dt><dd>${i.assessment.score} ${badge(i.assessment.tier)}</dd></div>` : ''}</dl>`;
}
function track(i, mini) {
  const main = STATUSES.filter(s => s !== 'Returned'), at = main.indexOf(i.status === 'Returned' ? 'Under Review' : i.status), fin = i.status === 'Completed';
  return `<ol class="track ${mini ? 'mini' : ''}" ${mini ? `style="min-width:120px;padding-top:8px" aria-label="${i.status}"` : ''}>${main.map((s, n) => `<li class="${n < at || fin ? 'done' : n === at ? 'now' : ''}">${mini ? '' : n === at && i.status === 'Returned' ? 'Returned' : s}</li>`).join('')}</ol>`;
}
function cycles(i, start) {
  const list = i.reviews.filter(r => r.status !== 'In Progress');
  if (!list.length) return '';
  const t = tpl(i.tid), qs = questions(t);
  return `<section><h2>Review history</h2>${[...list].reverse().map(r => `<details ${start && r === list[list.length - 1] ? 'open' : ''}><summary>Cycle ${r.cycle}: ${r.status} ${fmt(r.decided)} by ${e(user(r.decidedBy).name)}</summary>${r.reason ? `<p style="margin-bottom:10px">Reason: ${e(r.reason)}</p>` : ''}${table(['Question', 'Answer reviewed', 'Comment'], qs.map(q => [e(q.text), e(answerText(q, r.answers[q.id])) || 'No answer', e(r.comments[q.id]) || '<span class="mute">None</span>']))}</details>`).join('')}</section>`;
}
function tierBar(m, h, score) {
  m = Number(m); h = Number(h);
  if (!(m > 0 && m < h && h <= 100)) return '';
  return `<div class="tier"><span class="tl" style="width:${m}%">Low</span><span class="tm" style="width:${h - m}%">Medium ${m}+</span><span class="th" style="width:${100 - h}%">High ${h}+</span>${score == null ? '' : `<i style="left:${score}%"><b>${score}</b></i>`}</div>`;
}
function scoresNow(i) {
  const out = { ...(i.assessment?.scores || {}) };
  for (const k in D) if (k.startsWith('score-')) out[k.slice(6)] = D[k];
  return out;
}
function calcSummary(i) {
  const c = calculate(i, scoresNow(i)), t = tpl(i.tid);
  if (c.score == null) return '<p class="note">Enter a score from 0 to 100 for each text answer to see the result.</p>';
  const lines = c.sections.map(x => `<p class="eq"><strong>${e(x.s.name)}:</strong> ${x.rows.map(r => `(${r.score} × ${pc(r.q.weight)})`).join(' + ')} = <strong>${x.score}</strong></p>`).join('');
  return `<div class="row" style="gap:18px"><span class="big">${c.score}</span>${tierBadge(c.tier)}</div>${tierBar(t.medium, t.high, c.score)}${lines}<p class="eq"><strong>Overall:</strong> ${c.sections.map(x => `(${x.score} × ${pc(x.s.weight)})`).join(' + ')} = <strong>${c.score}</strong></p>`;
}
function assessment(i, rev) {
  const can = rev && ['Approved', 'Assessed'].includes(i.status), a = i.assessment, c = calculate(i, scoresNow(i)), saves = a?.saves || [];
  if (!can && !a) return '<section><h2>Risk assessment</h2><p class="note plain">No risk score has been recorded yet.</p></section>';
  return `<section><h2>Risk assessment</h2><p class="mute" style="margin-bottom:16px">Choice answers use the risk value set in the template. ${can ? 'Score each text answer from 0 (no risk) to 100 (highest risk).' : 'Text answers were scored by the reviewer.'} The overall score is calculated and can't be edited.</p><div id="calc">${calcSummary(i)}</div>
  ${c.sections.map((x, si) => `<h3 style="margin:22px 0 4px">${e(x.s.name)}, ${pc(x.s.weight)} of the total</h3><table class="stack"><thead><tr><th>Question</th><th>Answer</th><th class="num">Risk score</th><th class="num">Weight</th><th class="num">Contribution</th></tr></thead><tbody>${x.rows.map(r => { const id = `score-${r.q.id}`; return `<tr><td>${e(r.q.text)}</td><td>${r.source === 'unanswered' ? '<span class="err">No answer, counted as 100</span>' : e(r.answer)}</td><td class="num">${r.source === 'reviewer' && can ? `<input id="${id}" class="score ${errs[id] ? 'bad' : ''}" type="number" min="0" max="100" step="any" inputmode="decimal" aria-label="Risk score for: ${e(r.q.text)}" value="${e(val(id, a?.scores[r.q.id]))}"><br>${err(id)}` : r.score ?? 'Not scored'}</td><td class="num">${pc(r.q.weight)}</td><td class="num" id="pts-${r.q.id}">${r.points ?? 'Pending'}</td></tr>`; }).join('')}</tbody><tfoot><tr><td colspan="4">Section score</td><td class="num" id="ss-${si}">${x.score ?? 'Pending'}</td></tr></tfoot></table>`).join('')}
  <div style="margin-top:20px">${can ? area('as-notes', 'Assessment notes (optional)', a?.notes) : a.notes ? `<span class="lab">Assessment notes</span><p>${e(a.notes)}</p>` : ''}</div>
  ${can ? `<div class="bar">${btn('assess', i.status === 'Assessed' ? 'Update assessment' : 'Save assessment', { id: i.id }, 'pri')}</div>` : ''}
  ${saves.length > 1 ? `<details><summary>Score history (${saves.length} saves)</summary>${table(['Date', 'Score', 'Reviewer'], saves.map(s => [fmt(s.at), `${s.score} ${badge(s.tier)}`, e(user(s.by).name)]))}</details>` : ''}</section>`;
}
const advance = m => isRole('Risk Reviewer') && m.status !== 'Completed' ? btn('advance', m.status === 'Not Started' ? 'Start action' : 'Complete action', { id: m.id }, 'pri slim') : '';
function mitigation(i, rev) {
  if (!i.assessment) return '';
  const list = S.mitigations.filter(m => m.iid === i.id), canAdd = rev && i.status === 'Assessed';
  return `<section id="mit"><h2>Mitigation actions</h2><p class="mute">Each action has its own status. Completing an action does not complete the questionnaire lifecycle.</p>${list.map(m => `<div class="mit"><div class="row between"><strong>${e(m.desc)}</strong>${advance(m)}</div><span class="mute">${e(m.owner)}. Target ${fmt(m.due)}.${m.done ? ` Action completed ${fmt(m.done)}.` : ''}</span><div class="steps" role="img" aria-label="Action status: ${m.status}">${MIT.map((s, n) => `<span class="${n <= MIT.indexOf(m.status) ? 'on' : ''}">${s}</span>`).join('')}</div></div>`).join('') || '<p class="note plain" style="margin-top:12px">No mitigation actions yet.</p>'}
  ${canAdd ? `<h3 style="margin:22px 0 10px">Add an action</h3>${input('m-desc', 'Description', '')}<div class="grid" style="margin-top:14px">${input('m-owner', 'Owner', '')}${input('m-due', 'Target date', '', 'type="date"')}</div><div class="bar">${btn('addMit', 'Add mitigation action', { id: i.id })}</div>` : ''}</section>`;
}

/* ---------- guided walkthrough: every step calls the same actions as the buttons ---------- */
const GROUPS = [['0–1', 'login simulation and roles'], ['1–2', 'questionnaire configuration'], ['2–3', 'assignment, draft save and submission'], ['3–5', 'review and send back'], ['5–6', 'correction, resubmission and approval'], ['6–8', 'weighted assessment'], ['8–9', 'mitigation progression'], ['9–10', 'lifecycle completion and reassessment']];
const demo = () => inst(S.demoId);
const times = s => demo() ? demo().history.filter(h => h.to === s).length : 0;
const past = (...s) => demo() && s.includes(demo().status);
const later = () => past('Approved', 'Assessed', 'Completed');
const demoTpl = () => tpl(demo()?.tid) || [...S.templates].reverse().find(t => t.scenario);
const demoMit = () => S.mitigations.find(m => m.iid === S.demoId);
const demoAns = n => { const [a, b, c] = questions(demoTpl()); const all = { [a.id]: a.options[2]?.id, [b.id]: SCENARIO.vague, [c.id]: c.options[2]?.id }; if (n) delete all[c.id]; return all; };
const STEPS = [
  { g: 0, t: 'See the role accounts', d: 'Open the simulated sign-in and look at what each role can do.', to: () => 'signin', done: () => S.flags.roles.length > 1 || !!S.flags.configured || !!demo(), run() { S.flags.roles = [...ROLES]; } },
  { g: 1, who: 2, t: 'Configure the questionnaire', d: 'Open the security template. Check the 30, 30 and 40% weights, the answer risk values and the tiers, then save.', to: () => demoTpl() ? `builder-${demoTpl().id}` : 'templates', done: () => !!S.flags.configured || !!demo(), run() { A.saveTemplate(demoTpl()); } },
  { g: 2, who: 2, t: 'Assign it to Jordan Smith', d: 'Third party: Northwind Components. The form is filled in for you.', to: () => 'assignments', pre: () => ({ tid: demoTpl()?.id, pid: P.northwind, uid: U.jordan }), done: () => !!demo(), run() { A.assign({ tid: demoTpl().id, pid: P.northwind, uid: U.jordan, due: addDays(today(), 14) }); } },
  { g: 2, who: 3, t: 'Save a draft', d: 'Choose "No" for MFA, write a short privileged access answer, leave disaster recovery blank and save.', to: () => `respond-${S.demoId}`, after: () => 'dashboard', done: () => times('In Progress') > 0, run() { A.saveDraft(S.demoId, demoAns(true)); } },
  { g: 2, who: 3, t: 'Reopen the saved draft', d: 'Go back to the dashboard and choose Continue draft. The answers are still there.', to: () => 'dashboard', after: () => `respond-${S.demoId}`, done: () => !!S.flags.reopened || times('Submitted') > 0, run() { S.flags.reopened = true; } },
  { g: 2, who: 3, t: 'Submit the questionnaire', d: 'Choose "No plan in place" for disaster recovery, then submit.', to: () => `respond-${S.demoId}`, done: () => times('Submitted') > 0, run() { A.submit(S.demoId, { ...demoAns(), ...demo().answers }); } },
  { g: 3, who: 5, t: 'Start the review', d: 'Choose Start review on the Northwind record. It moves to Under Review.', to: () => `review-${S.demoId}`, done: () => times('Under Review') > 0, run() { A.startReview(S.demoId); } },
  { g: 3, who: 5, t: 'Comment on the privileged access answer', d: 'Ask for more detail and save the comment.', to: () => `review-${S.demoId}`, done: () => later() || times('Returned') > 0 || !!demo()?.reviews.some(r => Object.keys(r.comments).length), run() { A.saveComments(S.demoId, { [questions(demoTpl())[1].id]: SCENARIO.comment }); } },
  { g: 3, who: 5, t: 'Send it back', d: 'Give a reason and send it back for corrections.', to: () => `review-${S.demoId}`, done: () => later() || times('Returned') > 0, run() { A.sendBack(S.demoId, SCENARIO.reason, {}); } },
  { g: 4, who: 3, t: 'Correct and resubmit', d: 'Read the feedback beside the question, improve the answer and resubmit.', to: () => `respond-${S.demoId}`, done: () => later() || times('Submitted') > 1, run() { A.submit(S.demoId, { ...demoAns(), ...demo().answers, [questions(demoTpl())[1].id]: SCENARIO.fixed }); } },
  { g: 4, who: 5, t: 'Review the correction', d: 'Start the second review cycle. The earlier comment and answer are kept.', to: () => `review-${S.demoId}`, done: () => later() || times('Under Review') > 1, run() { A.startReview(S.demoId); } },
  { g: 4, who: 5, t: 'Approve', d: 'Approve the corrected answers.', to: () => `review-${S.demoId}`, done: () => !!later(), run() { A.approve(S.demoId, {}); } },
  { g: 5, who: 5, t: 'Assess the risk', d: 'Enter 40 for privileged access. With both answers above, the result is 82, High risk. Save it.', to: () => `review-${S.demoId}`, done: () => !!demo()?.assessment, run() { A.assess(S.demoId, Object.fromEntries(questions(demoTpl()).filter(q => !isChoice(q)).map(q => [q.id, 40])), SCENARIO.notes); } },
  { g: 6, who: 5, t: 'Create a mitigation action', d: 'Add a description, owner and target date. It starts as Not Started.', to: () => `review-${S.demoId}`, spot: 'mit', done: () => !!demoMit() || !!past('Completed'), run() { A.addMitigation(S.demoId, { desc: SCENARIO.action, owner: SCENARIO.owner, due: addDays(today(), 60) }); } },
  { g: 6, who: 5, t: 'Start the action', d: 'Move it from Not Started to In Progress.', to: () => `review-${S.demoId}`, spot: 'mit', done: () => demoMit() ? demoMit().status !== 'Not Started' : !!past('Completed'), run() { A.advanceMitigation(demoMit().id); } },
  { g: 6, who: 5, t: 'Complete the action', d: 'Move it to Completed. The questionnaire lifecycle stays at Assessed.', to: () => `review-${S.demoId}`, spot: 'mit', done: () => demoMit() ? demoMit().status === 'Completed' : !!past('Completed'), run() { A.advanceMitigation(demoMit().id); } },
  { g: 7, who: 2, t: 'Complete the questionnaire lifecycle', d: 'Choose Mark lifecycle Completed on the Northwind record.', to: () => `record-${S.demoId}`, after: () => 'reassessments', done: () => !!past('Completed'), run() { A.complete(S.demoId); } },
  { g: 7, who: 2, t: 'See the scheduled reassessment', d: 'High risk schedules it six months later. On the fixed demo date, that is May 10, 2027.', to: () => 'reassessments', done: () => !!S.flags.sawSchedule, run() {} }
];
const nextStep = () => STEPS.find(s => !s.done());
function coach() {
  if (!S.flags.coach || view === 'walkthrough') return '';
  const s = nextStep(), n = STEPS.indexOf(s);
  if (!s) return `<span class="g"><strong>Walkthrough finished.</strong> Reset the demo to run it again.</span>${btn('reset', 'Reset demo', {}, 'pri slim')}${btn('coachOff', 'Hide', {}, 'txt slim')}`;
  return `<span class="g"><strong>Step ${n + 1} of ${STEPS.length}: ${s.t}${s.who ? ` (${user(s.who).role})` : ''}.</strong> ${s.d}</span><span class="row">${btn('coachGo', 'Show me', {}, 'slim')}${btn('coachDo', 'Do it for me', {}, 'pri slim')}${btn('coachOff', 'Hide', {}, 'txt slim')}</span>`;
}
function spot(s) { if (s.spot) $(s.spot)?.scrollIntoView({ block: 'start' }); }

/* ---------- rendering ---------- */
function render() {
  const u = me(), alerts = openSchedules().filter(r => alertOf(r).level !== 'Scheduled').length, cur = PARENT[view] || view;
  const item = k => PAGES[k][1].includes(u.role) ? `<a href="#${k}" data-act="go" data-to="${k}" ${cur === k ? 'aria-current="page"' : ''}>${PAGES[k][0]}${k === 'reassessments' && alerts ? `<i title="Overdue or due soon">${alerts}</i>` : ''}</a>` : '';
  $('nav').innerHTML = ['dashboard', 'parties', 'templates', 'assignments', 'mitigations', 'reassessments', 'workflow', 'users'].map(item).join('') + '<div class="gap"></div>' + item('walkthrough') + item('verification');
  $('top').innerHTML = `<label for="who"><span class="hide">Demo role</span><select id="who">${ROLES.map(r => `<optgroup label="${r}">${S.users.filter(x => x.role === r && x.active).map(x => `<option value="${x.id}" ${x.id === u.id ? 'selected' : ''}>${e(r)}: ${e(x.name)}</option>`).join('')}</optgroup>`).join('')}</select></label>
    <label for="hist"><input type="checkbox" id="hist" ${S.historical ? 'checked' : ''}>${S.historical ? 'Fixed demo date: Nov 10, 2026' : `Using today's date: ${fmt(today())}`}</label><span class="push"></span>
    <span class="mute hide">Simulated, sample data</span>${btn('go', 'Sign out', { to: 'signin' }, 'slim txt')}${btn('reset', 'Reset demo', {}, 'slim')}<claude-comment></claude-comment><claude-share></claude-share>`;
  const top = $('main').scrollTop, id = document.activeElement?.id;
  $('main').innerHTML = PAGES[view][1].includes(u.role) ? V[view]() : denied(`This screen isn't available to the ${u.role} role.`);
  $('coach').innerHTML = coach();
  $('main').scrollTop = top;
  $('nav').querySelector('[aria-current]')?.scrollIntoView({ block: 'nearest', inline: 'center' });
  if (id && id !== 'main' && $(id)) $(id).focus({ preventScroll: true });
}
/* run an action, then refresh every screen part from the shared state */
function attempt(fn, ok, then) {
  try {
    const out = fn(); errs = {}; D = {}; dirty = false; save();
    if (then) open(typeof then === 'function' ? then(out) : then, { force: true }); else render();
    if (ok) toast(typeof ok === 'function' ? ok(out) : ok);
    return true;
  } catch (x) {
    if (!(x instanceof RuleError)) throw x;
    errs = {}; (x.errors || []).forEach(p => { errs[p.at] = errs[p.at] || p.msg; });
    render(); toast(x.message, true);
    const el = x.errors && $(x.errors[0].at); if (el) { el.focus(); el.scrollIntoView({ block: 'center' }); }
    return false;
  }
}
const collect = p => Object.fromEntries(Object.entries(D).filter(([k]) => k.startsWith(p)).map(([k, v]) => [k.slice(p.length), v]));
const v = id => $(id).value;
const at = path => path.split('.').reduce((o, k) => o[k], B);

const ACT = {
  go: d => open(d.to),
  signin: d => { signIn(d.id); open('dashboard'); toast(`Signed in as ${me().name}, ${me().role} (simulated).`); },
  filter: d => { filter = filter === d.s ? '' : d.s; render(); },
  reset: () => ask('Reset the demo?', 'This deletes your changes in this browser and restores the prepared sample records.', 'Reset demo', () => { seed(); filter = find = ''; save(); open('dashboard', { force: true }); toast('Demo reset to the prepared sample records.'); }, 'danger'),
  addParty: () => attempt(() => A.addParty({ name: v('p-name'), category: v('p-cat'), contact: v('p-contact') }), 'Third party added.'),
  delParty: d => attempt(() => A.deleteParty(d.id), 'Third party deleted.'),
  newVersion: d => attempt(() => A.newVersion(d.id), 'New editable version created.', id => `builder-${id}`),
  delTpl: d => ask('Delete this questionnaire?', `${tplName(tpl(d.id))} will be removed.`, 'Delete', () => attempt(() => A.deleteTemplate(d.id), 'Questionnaire deleted.'), 'danger'),
  saveTpl: () => attempt(() => A.saveTemplate(B), 'Questionnaire saved. All weights total 100%.', 'templates'),
  addSection: () => { B.sections.push(blankSection()); built(); },
  addQuestion: d => { at(d.path).push(blankQuestion()); built(); },
  addOption: d => { at(d.path).push(blankOption()); built(); },
  del: d => { at(d.path).splice(Number(d.n), 1); built(); },
  move: d => { const l = at(d.path), n = Number(d.n); if (n) l.splice(n - 1, 0, l.splice(n, 1)[0]); built(); },
  split: d => { const l = at(d.path), each = Math.floor(10000 / l.length) / 100; l.forEach((x, n) => { x.weight = n === l.length - 1 ? round2(100 - each * (l.length - 1)) : each; }); built(); },
  assign: () => { const f = { tid: v('a-tid'), pid: v('a-pid'), uid: v('a-uid'), due: v('a-due'), rid: pre.rid }; D = { 'a-tid': f.tid, 'a-pid': f.pid, 'a-uid': f.uid, 'a-due': f.due }; if (attempt(() => A.assign(f), `Assigned to ${user(f.uid)?.name}.`)) { pre = {}; render(); } },
  cancelAssign: d => ask('Cancel this assignment?', 'It has not been started, so it will be removed.', 'Cancel assignment', () => attempt(() => A.cancelAssignment(d.id), 'Assignment cancelled.'), 'danger'),
  draft: d => attempt(() => A.saveDraft(d.id, collect('ans-')), () => inst(d.id).status === 'Returned' ? 'Corrections saved. Resubmit when you are ready.' : 'Draft saved.'),
  submit: d => { if (attempt(() => A.submit(d.id, collect('ans-')), 'Submitted for review.')) $('main').scrollTop = 0; },
  startReview: d => attempt(() => A.startReview(d.id), 'Review started. Status is now Under Review.', `review-${d.id}`),
  comments: d => attempt(() => A.saveComments(d.id, collect('rc-')), 'Comments saved.'),
  sendBack: d => { if (attempt(() => A.sendBack(d.id, v('rv-reason'), collect('rc-')), 'Sent back to the submitter for corrections.')) $('main').scrollTop = 0; },
  approve: d => { if (attempt(() => A.approve(d.id, collect('rc-')), 'Approved. You can now assess the risk.')) $('main').scrollTop = 0; },
  assess: d => attempt(() => A.assess(d.id, scoresNow(inst(d.id)), v('as-notes')), c => `Assessment saved: ${c.score}, ${c.tier} risk.`),
  addMit: d => attempt(() => A.addMitigation(d.id, { desc: v('m-desc'), owner: v('m-owner'), due: v('m-due') }), 'Mitigation action added as Not Started.'),
  advance: d => { if (!dirty) return attempt(() => A.advanceMitigation(d.id), () => `Mitigation action is now ${byId(S.mitigations, d.id).status}.`); toast('Save or clear your other changes on this screen first.', true); },
  complete: d => { const i = inst(d.id), t = i.assessment.tier; ask('Mark this lifecycle Completed?', `${e(party(i.pid).name)} scored ${i.assessment.score}, ${t} risk. This is the final status. A reassessment will be scheduled for <strong>${fmt(addMonths(today(), INTERVAL[t]))}</strong>, ${INTERVAL[t]} months from ${fmt(today())} (POC placeholder interval).`, 'Mark Completed', () => attempt(() => A.complete(d.id), r => `Lifecycle completed. Reassessment scheduled for ${fmt(r.due)}.`, 'reassessments')); },
  startRe: d => { const r = byId(S.reassessments, d.id), i = inst(r.iid); open('assignments', { pre: { rid: r.id, pid: r.pid, tid: i.tid, uid: i.uid } }); },
  resched: d => { const r = byId(S.reassessments, d.id); ask('Reschedule reassessment', `${e(party(r.pid).name)}<br><br><label class="f" for="r-date"><span>New due date</span><input type="date" id="r-date" value="${r.due}"></label>`, 'Save date', () => attempt(() => A.reschedule(d.id, v('r-date')), 'Reassessment rescheduled.')); },
  cancelRe: d => ask('Cancel this reassessment?', `${e(party(byId(S.reassessments, d.id).pid).name)} will have no scheduled reassessment.`, 'Cancel reassessment', () => attempt(() => A.cancelReassessment(d.id), 'Reassessment cancelled.'), 'danger'),
  addUser: () => attempt(() => A.addUser({ name: v('u-name'), email: v('u-email'), role: v('u-role') }), 'User added.'),
  toggleUser: d => attempt(() => A.toggleUser(d.id), () => user(d.id).active ? 'User restored.' : 'User removed. Their history is kept.'),
  coachOff: () => { S.flags.coach = false; save(); render(); },
  coachOn: () => { S.flags.coach = true; save(); render(); toast('The walkthrough bar will show on the other screens.'); },
  coachGo: () => { const s = nextStep(), move = () => { dirty = false; if (s.who) signIn(s.who); open(s.to(), { pre: s.pre?.(), force: true }); spot(s); }; if (s) dirty ? ask('Leave without saving?', 'Your changes on this screen have not been saved.', 'Leave without saving', move, 'danger') : move(); },
  coachDo: () => { const s = nextStep(), run = () => { if (s.who) signIn(s.who); if (attempt(() => s.run(), `Done: ${s.t}.`, () => (s.after || s.to)())) spot(s); }; if (s) dirty ? ask('Leave without saving?', 'Your changes on this screen have not been saved.', 'Leave without saving', run, 'danger') : run(); }
};
function built() { dirty = true; errs = {}; render(); }

/* ---------- events ---------- */
document.addEventListener('click', ev => {
  const b = ev.target.closest('[data-act]');
  if (!b || b.disabled) return;
  ev.preventDefault(); ACT[b.dataset.act](b.dataset);
});
document.addEventListener('input', ev => {
  const x = ev.target;
  if (x.id === 'find') { find = x.value; $('recs').innerHTML = recordTable(); return; }
  if (['who', 'hist', 'r-date'].includes(x.id)) return;
  dirty = true;
  if ($('unsaved')) $('unsaved').textContent = 'You have unsaved changes.';
  if (x.dataset.b) {
    const p = x.dataset.b.split('.'), k = p.pop(), o = p.length ? at(p.join('.')) : B;
    o[k] = x.type === 'checkbox' ? x.checked : x.value;
    if (k === 'type') { if (isChoice(o) && !o.options.length) o.options = [blankOption('Yes', 0), blankOption('No', 100)]; return render(); }
    if (k === 'weight') { $('tot-all').innerHTML = totText('Section weights', total(B.sections)); B.sections.forEach((s, n) => { $(`tot-${n}`).innerHTML = Number(s.weight) === 0 && s.weight !== '' ? 'This section is not scored' : totText('Question weights', total(s.questions)); }); }
    if (k === 'medium' || k === 'high') $('b-tier').innerHTML = tierBar(B.medium, B.high);
    return;
  }
  D[x.type === 'radio' ? x.name : x.id] = x.value;
  if (x.id.startsWith('score-')) {
    const i = inst(arg), c = calculate(i, scoresNow(i));
    $('calc').innerHTML = calcSummary(i);
    c.sections.forEach((s, n) => { $(`ss-${n}`).textContent = s.score ?? 'Pending'; s.rows.forEach(r => { $(`pts-${r.q.id}`).textContent = r.points ?? 'Pending'; }); });
  }
});
document.addEventListener('change', ev => {
  if (ev.target.id === 'who') {
    const id = ev.target.value, sw = () => { dirty = false; signIn(id); filter = ''; const keep = PAGES[view][1].includes(me().role) && !arg && view !== 'signin'; open(keep ? view : 'dashboard', { focus: false }); toast(`Now viewing as ${me().name}, ${me().role}.`); };
    if (dirty) { ev.target.value = S.userId; ask('Leave without saving?', 'Your changes on this screen have not been saved.', 'Leave without saving', sw, 'danger'); } else sw();
  }
  if (ev.target.id === 'hist') { S.historical = ev.target.checked; save(); render(); toast(S.historical ? 'New activity is dated November 10, 2026.' : 'New activity uses today\'s actual date.'); }
});
addEventListener('hashchange', () => {
  const h = location.hash.slice(1), here = arg ? `${view}-${arg}` : view;
  if (!h || h === here) return;
  if (dirty) { history.replaceState(null, '', `#${here}`); }
  open(h);
});
addEventListener('storage', ev => { if (ev.key === STORE_KEY && !dirty) { load(); render(); } });
new MutationObserver(() => { for (const c of document.querySelectorAll('.stack td:not([data-l])')) c.dataset.l = c.closest('table').rows[0].cells[c.colSpan > 1 ? 0 : c.cellIndex]?.textContent || ''; }).observe($('main'), { childList: true, subtree: true });

/* ---------- start ---------- */
function start(kept) {
  load();
  open(location.hash.slice(1) || 'dashboard', { focus: false });
  if (kept && kept.here === (arg ? `${view}-${arg}` : view)) { D = kept.D || {}; if (kept.B && B) B = kept.B; pre = kept.pre || {}; dirty = kept.dirty; render(); }
}
const hot = window.claude?.hot;
hot?.snapshot?.(() => ({ here: arg ? `${view}-${arg}` : view, D, B, pre, dirty }));
hot?.ready ? hot.ready(start) : start(hot?.data);
