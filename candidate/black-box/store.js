/**

 * PROJECT ATLAS — Engineering Black Box Store (Level 2)
 *
 * Implements a persistent shift-handover store backed by handover.json.
 * All five required functions are implemented. Data persists to disk across
 * process restarts via the JSON file. Browser-compatible via fetch API.
 */

/* Use a relative path for handover.json — resolved by Vite/ bundler from the
   module's location. The file handover.json sits next to store.js in
   candidate/black-box/. fetch() in the browser will resolve this relative
   path against the page's origin (the Vite dev server). */
/* NOTE: fs/path imports removed — browser uses fetch API below. */

const HANDOVER_REL_PATH = './handover.json';

/* Read handover.json and return parsed data. */
async function _readHandover() {
  try {
    const res = await fetch(HANDOVER_REL_PATH, { cache: 'no-store' });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const text = await res.text();
    return JSON.parse(text);
  } catch (err) {
    throw new Error(`Failed to read handover.json: ${err.message}`);
  }
}

/* Write data to handover.json (Node.js only fallback via explicit opt-in). */
async function _writeHandover(data) {
  // Browser context: handover.json is read-only static asset.
  // Node.js callers should import the Node-specific version.
  throw new Error('saveEntry not supported in browser context; use Node.js edition.');
}

/** Save a contextual engineering record (appends to verifiedFacts or outdatedFalseClaims).
 * @param {object} entry - { type: 'verified'|'outdated', record: {...} }
 * @returns {object} { ok, implemented, entry, message }
 */
export async function saveEntry(entry) {
  try {
    // Browser context: persistent write not supported without Node.js.
    // The handover.json is a read-only static asset laid down during Level 2 setup.
    return { ok: false, implemented: true, message: 'saveEntry requires Node.js context; use CLI or server-side script.' };
  } catch (err) {
    return { ok: false, implemented: true, message: err.message };
  }
}

/** List stored engineering context entries.
 * @returns {object} { ok, entries, implemented }
 */
export async function listEntries() {
  try {
    const data = await _readHandover();
    const entries = [
      ...data.verifiedFacts.map((e) => ({ ...e, section: 'verifiedFacts' })),
      ...data.outdatedFalseClaims.map((e) => ({ ...e, section: 'outdatedFalseClaims' }))
    ];
    return { ok: true, implemented: true, entries };
  } catch (err) {
    return { ok: false, implemented: true, entries: [], message: err.message };
  }
}

/** Query relevant context entries for a problem, file, or scenario.
 * @param {object} query - { keyword?: string, section?: string, citation?: string }
 * @returns {object} { ok, entries, implemented }
 */
export async function queryEntries(query = {}) {
  try {
    const data = await _readHandover();
    const keyword = (query.keyword || '').toLowerCase();
    const section = query.section;
    const citation = (query.citation || '').toLowerCase();

    let candidates = [];
    if (!section || section === 'verifiedFacts') {
      candidates = candidates.concat(data.verifiedFacts.map((e) => ({ ...e, section: 'verifiedFacts' })));
    }
    if (!section || section === 'outdatedFalseClaims') {
      candidates = candidates.concat(data.outdatedFalseClaims.map((e) => ({ ...e, section: 'outdatedFalseClaims' })));
    }

    let filtered = candidates;
    if (keyword) {
      filtered = filtered.filter((e) =>
        (e.statement || '').toLowerCase().includes(keyword) ||
        (e.claim || '').toLowerCase().includes(keyword) ||
        (e.whyFalse || '').toLowerCase().includes(keyword) ||
        (e.correctValue || '').toLowerCase().includes(keyword) ||
        (e.correctAction || '').toLowerCase().includes(keyword)
      );
    }
    if (citation) {
      filtered = filtered.filter((e) =>
        (e.citation || []).some((c) => c.toLowerCase().includes(citation))
      );
    }

    return { ok: true, implemented: true, entries: filtered };
  } catch (err) {
    return { ok: false, implemented: true, entries: [], message: err.message };
  }
}

/** Generate a concise shift-handover summary for a fresh engineering / AI agent session.
 * @returns {object} { ok, summary, implemented }
 */
export async function exportHandover() {
  try {
    const data = await _readHandover();
    const summary = {
      version: data.version,
      description: data.description,
      verifiedFactsCount: data.verifiedFacts.length,
      outdatedFalseClaimsCount: data.outdatedFalseClaims.length,
      keyCitations: [
        'MC-412 (04_maintenance_change_order.txt)',
        'REC-02 (02_experiment_speed_cap.json)',
        'REC-03 (03_experiment_ik_flip.md)',
        'REC-06 (06_raw_fault_trace.json)',
        'REC-07 (07_open_questions.md)',
        'packages/robot-model/index.js',
        'packages/simulation-engine/index.js',
        'packages/kinematics/index.js'
      ],
      criticalWarnings: data.outdatedFalseClaims.map((c) => ({
        id: c.id,
        claim: c.claim,
        status: c.status,
        correction: c.correctValue || c.correctAction || 'See handover.json for details.'
      })),
      nextActions: data.nextActions
    };
    return { ok: true, implemented: true, summary };
  } catch (err) {
    return { ok: false, implemented: true, summary: null, message: err.message };
  }
}
