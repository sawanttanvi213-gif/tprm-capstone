/* Shared data model, workflow rules, scoring and sample data.
   Every screen reads and writes the one state object S through the actions in A. */
const ROLES = ['Admin', 'Risk Manager', 'Risk Submitter', 'Risk Reviewer'];
const STATUSES = ['Assigned', 'In Progress', 'Submitted', 'Under Review', 'Returned', 'Approved', 'Assessed', 'Completed'];
const TRANSITIONS = {
  Assigned: ['In Progress'],
  'In Progress': ['Submitted'],
  Submitted: ['Under Review'],
  'Under Review': ['Returned', 'Approved'],
  Returned: ['Submitted'],
  Approved: ['Assessed'],
  Assessed: ['Completed'],
  Completed: []
};
const EDITABLE = ['Assigned', 'In Progress', 'Returned'];
const REVIEW_STAGES = STATUSES.slice(2);
const TYPES = { radio: 'Single choice', select: 'Dropdown', text: 'Short text', textarea: 'Long text' };
const MIT = ['Not Started', 'In Progress', 'Completed'];
const INTERVAL = { High: 6, Medium: 12, Low: 24 };
const DUE_SOON_DAYS = 30;
const HISTORICAL_DATE = '2026-11-10';
const STORE_KEY = 'tprm-poc-v1';

let S = null;
let clock = null; // set only while sample data is being built

/* ---------- dates: local calendar days as YYYY-MM-DD ---------- */
const iso = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
const parse = s => { const [y, m, d] = s.split('-').map(Number); return new Date(y, m - 1, d); };
const today = () => clock || (S && S.historical ? HISTORICAL_DATE : iso(new Date()));
const addDays = (s, n) => { const d = parse(s); d.setDate(d.getDate() + n); return iso(d); };
function addMonths(s, n) {
  const d = parse(s), first = new Date(d.getFullYear(), d.getMonth() + n, 1);
  const last = new Date(first.getFullYear(), first.getMonth() + 1, 0).getDate();
  return iso(new Date(first.getFullYear(), first.getMonth(), Math.min(d.getDate(), last)));
}
const daysUntil = s => Math.round((parse(s) - parse(today())) / 864e5);
const fmt = s => s ? parse(s).toLocaleDateString('en-US', { year: 'numeric', month: 'short', day: 'numeric' }) : 'Not set';
const validDate = s => /^\d{4}-\d{2}-\d{2}$/.test(s || '') && iso(parse(s)) === s;

/* ---------- lookups ---------- */
const byId = (list, id) => list.find(x => String(x.id) === String(id));
const user = id => byId(S.users, id);
const me = () => user(S.userId);
const party = id => byId(S.parties, id) || { name: 'Unknown' };
const tpl = id => byId(S.templates, id);
const inst = id => byId(S.instances, id);
const nid = k => (S.seq[k] = (S.seq[k] || 0) + 1);
const clone = x => JSON.parse(JSON.stringify(x));
const round2 = n => Math.round((n + Number.EPSILON) * 100) / 100;
const questions = t => t.sections.flatMap(s => s.questions);
const isChoice = q => q.type === 'radio' || q.type === 'select';
const answered = v => v != null && String(v).trim() !== '';
const answerText = (q, v) => !answered(v) ? '' : isChoice(q) ? (byId(q.options, v) || {}).text || '' : String(v);
const missingRequired = (t, ans) => questions(t).filter(q => q.required && !answered(ans[q.id]));
const templateUsed = id => S.instances.some(i => i.tid === id);
const currentReview = i => i.reviews[i.reviews.length - 1];
const lastReturn = i => [...i.reviews].reverse().find(r => r.status === 'Returned');

class RuleError extends Error { constructor(msg, extra) { super(msg); Object.assign(this, extra); } }
const need = (ok, msg, extra) => { if (!ok) throw new RuleError(msg, extra); };
const role = (...r) => need(r.includes(me().role), `Your role (${me().role}) can't do this. It belongs to the ${r.join(' or ')}.`);

function canSee(i, u = me()) {
  if (u.role === 'Risk Submitter') return i.uid === u.id;
  if (u.role === 'Risk Reviewer') return REVIEW_STAGES.includes(i.status);
  return true;
}
const visible = () => S.instances.filter(i => canSee(i)).sort((a, b) => b.id - a.id);
const responseOverdue = i => EDITABLE.includes(i.status) && i.due && i.due < today();

/* ---------- workflow ---------- */
function setStatus(i, to, note) {
  need((TRANSITIONS[i.status] || []).includes(to), `A questionnaire can't move from ${i.status} to ${to}.`);
  i.history.push({ from: i.status, to, by: S.userId, at: today(), note: note || '' });
  i.status = to;
}

/* ---------- scoring ---------- */
const num = v => v === '' || v == null || isNaN(Number(v)) ? null : Number(v);
const inRange = n => n != null && n >= 0 && n <= 100;
const near = (a, b) => Math.abs(a - b) < 0.011;
const total = list => round2(list.reduce((n, x) => n + (num(x.weight) || 0), 0));
const tierFor = (score, t) => score >= Number(t.high) ? 'High' : score >= Number(t.medium) ? 'Medium' : 'Low';

/* Returns [{at, msg}]; "at" is the id of the field the message belongs to. */
function templateErrors(t) {
  const out = [], add = (at, msg) => out.push({ at, msg });
  if (!answered(t.name)) add('b-name', 'Enter a title.');
  const m = num(t.medium), h = num(t.high);
  if (m == null || h == null || !(m > 0 && m < h && h <= 100))
    add('b-medium', 'Medium must start above 0, High must start above Medium, and High can\'t start above 100.');
  if (!t.sections.length) add('b-sections', 'Add at least one section.');
  t.sections.forEach((s, si) => {
    const S1 = `Section ${si + 1}`;
    const sw = num(s.weight);
    if (!answered(s.name)) add(`s-name-${s.id}`, `${S1} needs a name.`);
    if (!inRange(sw)) add(`s-weight-${s.id}`, `${S1} needs a weight from 0 to 100. Use 0 if it isn't scored.`);
    if (!s.questions.length) add(`s-name-${s.id}`, `${S1} needs at least one question.`);
    s.questions.forEach((q, qi) => {
      const Q1 = `${S1}, question ${qi + 1}`, qw = num(q.weight) || 0;
      if (!answered(q.text)) add(`q-text-${q.id}`, `${Q1} needs question text.`);
      if (!inRange(num(q.weight === '' ? 0 : q.weight))) add(`q-weight-${q.id}`, `${Q1} needs a weight from 0 to 100.`);
      if (sw === 0 && qw) add(`q-weight-${q.id}`, `${Q1} can't carry weight because its section is 0%.`);
      if (isChoice(q)) {
        const texts = q.options.map(o => String(o.text).trim().toLowerCase());
        if (texts.length < 1 || texts.some(x => !x)) add(`q-text-${q.id}`, `${Q1} needs answer options, and none can be blank.`);
        else if (new Set(texts).size !== texts.length) add(`q-text-${q.id}`, `${Q1} has duplicate answer options.`);
        q.options.forEach((o, oi) => {
          const v = num(o.score);
          if ((qw && sw && v == null) || (v != null && !inRange(v)) || (v == null && answered(o.score)))
            add(`o-score-${o.id}`, `${Q1}, option ${oi + 1} needs a risk value from 0 to 100.`);
        });
      }
    });
    if (sw > 0 && s.questions.length && !near(total(s.questions), 100))
      add(`s-total-${s.id}`, `${S1} question weights total ${total(s.questions)}%. They must total 100%.`);
  });
  if (t.sections.length && !near(total(t.sections), 100))
    add('b-total', `Section weights total ${total(t.sections)}%. They must total 100%.`);
  return out;
}

/* Full calculation for one questionnaire. "scores" holds the reviewer's text scores. */
function calculate(i, scores) {
  const t = tpl(i.tid), sections = [];
  let overall = 0, complete = true;
  for (const s of t.sections) {
    if (!Number(s.weight)) continue;
    let ss = 0, ok = true;
    const rows = s.questions.filter(q => Number(q.weight)).map(q => {
      const v = i.answers[q.id];
      let score, source;
      if (!answered(v)) { score = 100; source = 'unanswered'; }
      else if (isChoice(q)) { score = Number(byId(q.options, v).score); source = 'option'; }
      else { score = num(scores[q.id]); source = 'reviewer'; if (!inRange(score)) score = null; }
      if (score == null) ok = false; else ss += score * Number(q.weight) / 100;
      return { q, answer: answerText(q, v), score, source, points: score == null ? null : round2(score * Number(q.weight) / 100) };
    });
    if (ok) overall += ss * Number(s.weight) / 100; else complete = false;
    sections.push({ s, rows, score: ok ? round2(ss) : null, points: ok ? round2(ss * Number(s.weight) / 100) : null });
  }
  overall = complete ? round2(overall) : null;
  return { sections, score: overall, tier: complete ? tierFor(overall, t) : null };
}

/* ---------- reassessment ---------- */
const openSchedules = () => S.reassessments.filter(r => r.status === 'Scheduled').sort((a, b) => a.due < b.due ? -1 : 1);
function alertOf(r) {
  const d = daysUntil(r.due), p = n => `${n} day${n === 1 ? '' : 's'}`;
  if (d < 0) return { level: 'Overdue', msg: `Overdue by ${p(-d)}` };
  return { level: d <= DUE_SOON_DAYS ? 'Due soon' : 'Scheduled', msg: d === 0 ? 'Due today' : `Due in ${p(d)}` };
}

/* ---------- actions: each checks the role and the workflow before changing S ---------- */
const A = {
  saveTemplate(draft) {
    role('Risk Manager');
    const errors = templateErrors(draft);
    need(!errors.length, errors.length === 1 ? errors[0].msg : `Fix ${errors.length} problems before saving.`, { errors });
    const t = clone(draft);
    t.name = t.name.trim(); t.medium = Number(t.medium); t.high = Number(t.high);
    t.sections.forEach(s => {
      s.weight = Number(s.weight);
      s.questions.forEach(q => {
        q.weight = Number(q.weight) || 0;
        q.options = isChoice(q) ? q.options.map(o => ({ ...o, text: o.text.trim(), score: num(o.score) })) : [];
      });
    });
    const old = t.id && tpl(t.id);
    if (old) {
      need(!templateUsed(t.id), 'This template has been assigned, so it is locked. Create a new version instead.');
      Object.assign(old, t);
    } else { t.id = nid('t'); t.version = t.version || 1; t.created = today(); S.templates.push(t); }
    if (t.scenario) S.flags.configured = true;
    return t.id;
  },
  newVersion(id) {
    role('Risk Manager');
    const t = clone(tpl(id));
    t.version = Math.max(...S.templates.filter(x => x.name === t.name).map(x => x.version)) + 1;
    t.created = today();
    t.sections.forEach(s => { s.id = nid('x'); s.questions.forEach(q => { q.id = nid('x'); q.options.forEach(o => { o.id = nid('x'); }); }); });
    t.id = nid('t'); S.templates.push(t);
    return t.id;
  },
  deleteTemplate(id) {
    role('Risk Manager');
    need(!templateUsed(Number(id)), 'This template has been assigned, so it can\'t be deleted.');
    S.templates = S.templates.filter(t => t.id !== Number(id));
  },
  addParty(p) {
    role('Risk Manager');
    need(answered(p.name), 'Enter a third party name.', { errors: [{ at: 'p-name', msg: 'Enter a name.' }] });
    need(!S.parties.some(x => x.name.toLowerCase() === p.name.trim().toLowerCase()), 'That third party already exists.', { errors: [{ at: 'p-name', msg: 'Already exists.' }] });
    S.parties.push({ id: nid('p'), name: p.name.trim(), category: p.category.trim(), contact: p.contact.trim() });
  },
  deleteParty(id) {
    role('Risk Manager');
    need(!S.instances.some(i => i.pid === Number(id)), `${party(id).name} has questionnaires, so it can't be deleted.`);
    S.parties = S.parties.filter(p => p.id !== Number(id));
  },
  assign(f) {
    role('Risk Manager');
    const errors = [];
    if (!tpl(f.tid)) errors.push({ at: 'a-tid', msg: 'Choose a template.' });
    if (!byId(S.parties, f.pid)) errors.push({ at: 'a-pid', msg: 'Choose a third party.' });
    const u = user(f.uid);
    if (!u || u.role !== 'Risk Submitter' || !u.active) errors.push({ at: 'a-uid', msg: 'Choose an active Risk Submitter.' });
    if (!validDate(f.due)) errors.push({ at: 'a-due', msg: 'Choose a due date.' });
    else if (f.due < today()) errors.push({ at: 'a-due', msg: 'The due date can\'t be in the past.' });
    need(!errors.length, 'Complete the highlighted fields.', { errors });
    const t = tpl(f.tid);
    need(!templateErrors(t).length, 'This template\'s scoring isn\'t complete, so it can\'t be assigned.');
    const i = { id: nid('i'), tid: t.id, pid: Number(f.pid), uid: u.id, due: f.due, status: 'Assigned', assigned: today(), submitted: null, completed: null,
      answers: {}, reviews: [], assessment: null, history: [{ from: '', to: 'Assigned', by: S.userId, at: today(), note: '' }] };
    S.instances.push(i);
    const r = f.rid && byId(S.reassessments, f.rid);
    if (r && r.status === 'Scheduled' && r.pid === i.pid) { r.next = i.id; i.history[0].note = `Reassessment following questionnaire #${r.iid}`; }
    if (t.scenario && !S.demoId && !clock) S.demoId = i.id;
    return i.id;
  },
  cancelAssignment(id) {
    role('Risk Manager');
    need(inst(id).status === 'Assigned', 'Only an assignment that hasn\'t been started can be cancelled.');
    S.instances = S.instances.filter(i => i.id !== Number(id));
    S.reassessments.forEach(r => { if (r.next === Number(id)) r.next = null; });
    if (S.demoId === Number(id)) S.demoId = null;
  },
  _answers(i, ans) {
    role('Risk Submitter');
    need(i.uid === S.userId, 'This questionnaire is assigned to someone else.');
    need(EDITABLE.includes(i.status), 'Submitted answers are read-only unless a reviewer returns them.');
    for (const q of questions(tpl(i.tid))) {
      if (!(q.id in ans)) continue;
      const v = ans[q.id];
      if (!answered(v)) { delete i.answers[q.id]; continue; }
      need(!isChoice(q) || byId(q.options, v), 'Choose a valid option for each choice question.');
      i.answers[q.id] = isChoice(q) ? Number(v) : String(v).trim();
    }
  },
  saveDraft(id, ans) {
    const i = inst(id);
    A._answers(i, ans);
    i.saved = today();
    if (i.status === 'Assigned') setStatus(i, 'In Progress', 'Draft saved');
  },
  submit(id, ans) {
    const i = inst(id), t = tpl(i.tid);
    role('Risk Submitter');
    need(i.uid === S.userId, 'This questionnaire is assigned to someone else.');
    need(EDITABLE.includes(i.status), 'This questionnaire has already been submitted.');
    const miss = missingRequired(t, { ...i.answers, ...ans });
    need(!miss.length, `Answer ${miss.length} required question${miss.length > 1 ? 's' : ''} before submitting.`, { errors: miss.map(q => ({ at: `ans-${q.id}`, msg: 'This question is required.' })) });
    A._answers(i, ans);
    if (i.status === 'Assigned') setStatus(i, 'In Progress', 'Answers saved');
    setStatus(i, 'Submitted', i.status === 'Returned' ? 'Resubmitted with corrections' : '');
    i.submitted = today();
  },
  startReview(id) {
    role('Risk Reviewer');
    const i = inst(id);
    setStatus(i, 'Under Review', `Review cycle ${i.reviews.length + 1}`);
    i.reviews.push({ cycle: i.reviews.length + 1, reviewer: S.userId, status: 'In Progress', started: today(), decided: null, reason: '', comments: {}, answers: clone(i.answers) });
  },
  saveComments(id, comments) {
    role('Risk Reviewer');
    const i = inst(id), r = currentReview(i);
    need(i.status === 'Under Review', 'Comments can be changed only while the questionnaire is Under Review.');
    for (const [q, v] of Object.entries(comments)) answered(v) ? r.comments[q] = v.trim() : delete r.comments[q];
  },
  sendBack(id, reason, comments) {
    role('Risk Reviewer');
    const i = inst(id);
    need(answered(reason), 'Give a reason so the submitter knows what to correct.', { errors: [{ at: 'rv-reason', msg: 'A send-back reason is required.' }] });
    A.saveComments(id, comments || {});
    setStatus(i, 'Returned', reason.trim());
    Object.assign(currentReview(i), { status: 'Returned', reason: reason.trim(), decided: today(), decidedBy: S.userId });
  },
  approve(id, comments) {
    role('Risk Reviewer');
    const i = inst(id);
    A.saveComments(id, comments || {});
    setStatus(i, 'Approved', '');
    Object.assign(currentReview(i), { status: 'Approved', decided: today(), decidedBy: S.userId });
  },
  assess(id, scores, notes) {
    role('Risk Reviewer');
    const i = inst(id);
    need(['Approved', 'Assessed'].includes(i.status), 'Approve the questionnaire before assessing risk.');
    const c = calculate(i, scores), errors = [], keep = {};
    c.sections.forEach(x => x.rows.forEach(r => {
      if (r.source !== 'reviewer') return;
      if (r.score == null) errors.push({ at: `score-${r.q.id}`, msg: 'Enter a score from 0 to 100.' }); else keep[r.q.id] = r.score;
    }));
    need(!errors.length, 'Score every text answer from 0 to 100.', { errors });
    const saves = i.assessment ? i.assessment.saves : [];
    saves.push({ score: c.score, tier: c.tier, at: today(), by: S.userId });
    i.assessment = { scores: keep, notes: (notes || '').trim(), score: c.score, tier: c.tier, at: today(), by: S.userId, saves };
    if (i.status === 'Approved') setStatus(i, 'Assessed', `Score ${c.score}, ${c.tier} risk`);
    return c;
  },
  addMitigation(id, f) {
    role('Risk Reviewer');
    need(inst(id).assessment, 'Complete the risk assessment before adding mitigation actions.');
    const errors = [];
    if (!answered(f.desc)) errors.push({ at: 'm-desc', msg: 'Describe the action.' });
    if (!answered(f.owner)) errors.push({ at: 'm-owner', msg: 'Enter an owner.' });
    if (!validDate(f.due)) errors.push({ at: 'm-due', msg: 'Choose a target date.' });
    need(!errors.length, 'Complete the highlighted fields.', { errors });
    S.mitigations.push({ id: nid('m'), iid: Number(id), desc: f.desc.trim(), owner: f.owner.trim(), due: f.due, status: 'Not Started', done: null, log: [{ to: 'Not Started', at: today(), by: S.userId }] });
  },
  advanceMitigation(id) {
    role('Risk Reviewer');
    const m = byId(S.mitigations, id), next = MIT[MIT.indexOf(m.status) + 1];
    need(next, 'This action is already Completed.');
    m.status = next; m.log.push({ to: next, at: today(), by: S.userId });
    if (next === 'Completed') m.done = today();
  },
  complete(id) {
    role('Risk Manager');
    const i = inst(id);
    setStatus(i, 'Completed', '');
    i.completed = today();
    S.reassessments.forEach(r => { if (r.pid === i.pid && r.status === 'Scheduled') { r.status = 'Completed'; r.closed = today(); r.next = i.id; } });
    const tier = i.assessment.tier, r = { id: nid('r'), pid: i.pid, iid: i.id, tier, score: i.assessment.score, due: addMonths(today(), INTERVAL[tier]), status: 'Scheduled', created: today(), next: null, closed: null };
    S.reassessments.push(r);
    return r;
  },
  reschedule(id, due) {
    role('Risk Manager');
    need(validDate(due), 'Choose a valid date.');
    byId(S.reassessments, id).due = due;
  },
  cancelReassessment(id) {
    role('Risk Manager');
    Object.assign(byId(S.reassessments, id), { status: 'Cancelled', closed: today() });
  },
  addUser(f) {
    role('Admin');
    const errors = [], mail = f.email.trim().toLowerCase();
    if (!answered(f.name)) errors.push({ at: 'u-name', msg: 'Enter a name.' });
    if (!/^\S+@\S+\.\S+$/.test(mail)) errors.push({ at: 'u-email', msg: 'Enter a valid email address.' });
    else if (S.users.some(u => u.email === mail)) errors.push({ at: 'u-email', msg: 'That email is already in use.' });
    if (!ROLES.includes(f.role)) errors.push({ at: 'u-role', msg: 'Choose a role.' });
    need(!errors.length, 'Complete the highlighted fields.', { errors });
    S.users.push({ id: nid('u'), name: f.name.trim(), email: mail, role: f.role, active: true });
  },
  toggleUser(id) {
    role('Admin');
    need(Number(id) !== S.userId, 'You can\'t remove the account you are using.');
    const u = user(id); u.active = !u.active;
  }
};
const as = (uid, fn) => { const was = S.userId; S.userId = uid; try { return fn(); } finally { S.userId = was; } };

/* ---------- fictional sample data, built by running the same actions ---------- */
const U = { admin: 1, manager: 2, jordan: 3, maya: 4, dana: 5, sam: 6 };
const P = { northwind: 1, xyz: 2, abc: 3, harbor: 4, lakeside: 5, bright: 6 };
const T = { security: 1, manufacturer: 2, supplier: 3 };
const SCENARIO = {
  vague: 'Admins get access when they need it.',
  comment: 'Who approves privileged access, how often is it reviewed, and how is it removed when someone leaves?',
  reason: 'The privileged access answer is too general to score. Please describe approval, review and removal, then resubmit.',
  fixed: 'The IT lead approves privileged access by ticket. Accounts are reviewed once a year and removed within 5 business days of departure. Shared admin accounts are still used on two legacy systems.',
  notes: 'MFA is not enforced and there is no disaster recovery plan. Privileged access is partly controlled.',
  action: 'Enforce MFA on all remote and administrative accounts', owner: 'Northwind IT lead (sample)'
};

function seed() {
  S = { v: 1, historical: true, userId: U.manager, seq: {}, users: [], parties: [], templates: [], instances: [], mitigations: [], reassessments: [], flags: { roles: ['Risk Manager'], coach: true }, demoId: null };
  [['Alex Admin', 'admin@example.com', 0], ['Riley Manager', 'manager@example.com', 1], ['Jordan Smith', 'jsmith@example.com', 2], ['Maya Lee', 'mlee@example.com', 2], ['Dana Cohen', 'dcohen@example.com', 3], ['Sam Patel', 'sam.patel@example.com', 3]]
    .forEach(([name, email, r]) => S.users.push({ id: nid('u'), name, email, role: ROLES[r], active: true }));
  [['Northwind Components', 'Component supplier'], ['XYZ Logistics', 'Logistics provider'], ['ABC Manufacturing', 'External manufacturer'], ['Harborline Packaging', 'Packaging supplier'], ['Lakeside Analytical Labs', 'Testing laboratory'], ['Brightwell Cold Storage', 'Warehousing provider']]
    .forEach(([name, category]) => S.parties.push({ id: nid('p'), name, category, contact: name.split(' ')[0].toLowerCase() + '@example.com' }));

  const Q = (type, text, weight, required, opts = []) => ({ id: nid('x'), type, text, weight, required, options: opts.map(([t, score]) => ({ id: nid('x'), text: t, score })) });
  const Sec = (name, desc, weight, qs) => ({ id: nid('x'), name, desc, weight, questions: qs });
  const Tpl = (name, desc, sections, created, scenario) => { S.templates.push({ id: nid('t'), name, desc, version: 1, medium: 40, high: 70, created, scenario: !!scenario, sections }); };
  Tpl('Third-Party Security Assessment', 'Access control and continuity questions. This is the prepared walkthrough template.', [
    Sec('Security and Continuity', 'Covers account protection, privileged access and recovery.', 100, [
      Q('radio', 'Is multi-factor authentication (MFA) enforced for remote and administrative access?', 30, true, [['Yes, for all accounts', 0], ['For some accounts', 50], ['No', 100]]),
      Q('textarea', 'Describe how privileged access is approved, reviewed and removed.', 30, true),
      Q('select', 'Does the third party have a disaster recovery plan?', 40, true, [['Yes, tested in the last 12 months', 0], ['Yes, but not tested', 50], ['No plan in place', 100]])
    ])], '2026-11-02', true);
  Tpl('External Manufacturer Assessment', 'Quality and supply questions for external manufacturers.', [
    Sec('Quality and Compliance', 'Good manufacturing practice and deviation handling.', 60, [
      Q('radio', 'Does the site meet GMP requirements?', 50, true, [['Yes', 0], ['Partially', 50], ['No', 100]]),
      Q('textarea', 'Describe how deviations are recorded and closed.', 50, true)]),
    Sec('Supply Continuity', 'Backup capacity and recovery from disruption.', 40, [
      Q('select', 'What backup manufacturing capacity is available?', 60, true, [['Qualified second site', 0], ['Second site, not qualified', 50], ['Single site, no backup', 100]]),
      Q('text', 'What is the typical recovery time after a disruption?', 40, true),
      Q('textarea', 'Anything else the reviewer should know?', 0, false)])
  ], '2025-10-06');
  Tpl('Supplier Quality Assessment', 'General quality questions for suppliers.', [
    Sec('Quality System', 'Certification and complaint handling.', 100, [
      Q('radio', 'Is there a documented quality management system?', 60, true, [['Yes, independently audited', 0], ['Yes, internal only', 50], ['No', 100]]),
      Q('textarea', 'Describe how complaints are investigated.', 40, true)])
  ], '2025-10-06');

  const [m1, m2, m3, m4] = questions(tpl(T.manufacturer)), [s1, s2] = questions(tpl(T.supplier));
  const mf = (a, b, c, d) => ({ [m1.id]: m1.options[a].id, [m2.id]: b, [m3.id]: m3.options[c].id, [m4.id]: d });
  const sq = (a, b) => ({ [s1.id]: s1.options[a].id, [s2.id]: b });
  const at = (d, uid, fn) => { clock = d; return as(uid, fn); };
  const run = (tid, pid, uid, [d0, due, d1, d2, d3, d4], ans, scores, notes, rev = U.dana) => {
    const id = at(d0, U.manager, () => A.assign({ tid, pid, uid, due }));
    if (d1) at(d1, uid, () => A.submit(id, ans));
    if (d2) at(d2, rev, () => { A.startReview(id); A.approve(id); });
    if (d3) at(d3, rev, () => A.assess(id, scores, notes));
    if (d4) at(d4, U.manager, () => A.complete(id));
    return id;
  };
  try {
    run(T.supplier, P.xyz, U.jordan, ['2025-11-03', '2025-11-17', '2025-11-12', '2025-11-20', '2025-11-24', '2025-12-01'], sq(1, 'Complaints are logged in a shared inbox and answered within two weeks.'), { [s2.id]: 60 }, 'Internal quality system only. Complaint handling is informal.');
    const h = run(T.manufacturer, P.harbor, U.maya, ['2026-03-30', '2026-04-13', '2026-04-10', '2026-04-16', '2026-04-20', null], mf(2, 'Deviations are tracked by email.', 2, 'Six to eight weeks'), { [m2.id]: 70, [m4.id]: 60 }, 'GMP gaps and no backup site.');
    at('2026-04-21', U.dana, () => A.addMitigation(h, { desc: 'Provide a GMP remediation plan with dates', owner: 'Harborline quality lead (sample)', due: '2026-06-30' }));
    at('2026-04-24', U.dana, () => A.advanceMitigation(1));
    at('2026-04-28', U.manager, () => A.complete(h));
    at('2026-06-22', U.dana, () => A.advanceMitigation(1));
    run(T.manufacturer, P.abc, U.jordan, ['2026-08-17', '2026-08-31', '2026-08-27', '2026-09-02', '2026-09-08', '2026-09-15'], mf(0, 'Deviations are recorded in the quality system and closed within 30 days.', 1, 'Under one week'), { [m2.id]: 10, [m4.id]: 20 }, 'Strong controls. The second site still needs qualification.', U.sam);
    const b = run(T.supplier, P.bright, U.maya, ['2026-10-05', '2026-10-19', '2026-10-15', '2026-10-21', '2026-10-26'], sq(1, 'The site manager reviews each complaint and writes a short summary.'), { [s2.id]: 45 }, 'Moderate risk. Complaint reviews need a standard form.');
    at('2026-10-27', U.dana, () => A.addMitigation(b, { desc: 'Introduce a standard complaint investigation form', owner: 'Brightwell site manager (sample)', due: '2026-12-15' }));
    at('2026-11-04', U.dana, () => A.advanceMitigation(2));
    run(T.manufacturer, P.lakeside, U.jordan, ['2026-10-12', '2026-10-30', '2026-10-28', '2026-11-03'], mf(1, 'Deviations are logged on paper and reviewed each month.', 1, 'About three weeks'), null, null, U.sam);
    const l = run(T.supplier, P.lakeside, U.maya, ['2026-10-19', '2026-11-16', '2026-11-02'], sq(0, 'Complaints are handled by the lab.'));
    at('2026-11-05', U.dana, () => { A.startReview(l); A.sendBack(l, 'The complaint process needs more detail before it can be approved.', { [s2.id]: 'Please describe who investigates, the time limit and how the outcome is recorded.' }); });
    run(T.manufacturer, P.xyz, U.maya, ['2026-10-26', '2026-11-13', '2026-11-09'], mf(0, 'Deviations are recorded within one day and reviewed weekly by quality.', 0, 'Two weeks'));
    const d = run(T.supplier, P.abc, U.maya, ['2026-10-28', '2026-11-20']);
    at('2026-11-06', U.maya, () => A.saveDraft(d, { [s1.id]: s1.options[0].id }));
    run(T.manufacturer, P.bright, U.jordan, ['2026-10-20', '2026-11-06']);
  } finally { clock = null; }
}

/* ---------- storage: this browser only ---------- */
let storageOk = true;
function save() { try { localStorage.setItem(STORE_KEY, JSON.stringify(S)); storageOk = true; } catch (e) { storageOk = false; } }
function load() {
  try { const x = JSON.parse(localStorage.getItem(STORE_KEY)); if (x && x.v === 1) { S = x; return; } } catch (e) { storageOk = false; }
  seed(); save();
}
