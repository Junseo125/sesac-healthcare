/**
 * 서울헬스데이터랩 인사이트 — sesac-healthcare 실습 데이터 대시보드 (Apps Script 웹앱)
 *
 * 파일 3개로 동작한다: appsscript.json · Code.gs · frontend.html
 *
 * 처음 한 번:
 *   1) 스크립트 속성에 Anthropic API 키가 있어야 한다(ANTHROPIC_API_KEY 권장. 'sk-ant-'로 시작하는 값이면 이름이 달라도 찾는다).
 *   2) 편집기에서 setupData 를 실행 → 스프레드시트 appsscripts_test 에 hc_* 시트 12개 + hc__meta 가 추가된다.
 *      (hc_ 로 시작하지 않는 기존 시트는 건드리지 않는다. 지금 SEED에 없는 옛 hc_* 데이터 시트는 지운다.)
 *   데이터 원칙: 공공기관이 공개한 실제 통계만 쓴다(합성·가짜 자료 없음).
 *   3) 배포 > 새 배포 > 웹 앱.
 *
 * 데이터 흐름: SEED(아래, 저장소에서 집계) → setupData → 시트(원본 역할) → getDashboard → frontend.html
 *             질문 → generateInsight → 시트 데이터로 맥락 구성 → Claude API → 구조화된 인사이트(JSON)
 */

const APP = {
  TITLE: '서울헬스데이터랩 인사이트',
  SHEET_FILE_NAME: 'appsscripts_test',
  SHEET_PREFIX: 'hc_',
  META_SHEET: 'hc__meta',
  LOG_SHEET: 'hc__insight_log',
  MODEL: 'claude-opus-5-5',
  API_URL: 'https://api.anthropic.com/v1/messages',
  API_VERSION: '2026-10-21',
  FALLBACK_BETA: 'server-side-fallback-2026-07-01',
  MAX_TOKENS: 16000,
  CACHE_SECONDS: 21600,          // CacheService 최대 6시간
  DASH_CACHE_KEY: 'hc_dash_v4',
  RATE_LIMIT_PER_HOUR: 30,       // API 비용 보호: 스크립트 전체 시간당 질문 수
  QUESTION_MAX_CHARS: 500,
  KEY_NAMES: ['ANTHROPIC_API_KEY', 'CLAUDE_API_KEY', 'ANTHROPIC_KEY'],
};

const DEPTH_TO_EFFORT = { quick: 'low', standard: 'medium', deep: 'high' };
const DEPTH_TO_MAX_TOKENS = { quick: 8000, standard: 12000, deep: 16000 };  // 사고 토큰 포함. 출력 JSON 자체는 작다

/* ───────────────────────────── 웹앱 진입점 ───────────────────────────── */

function doGet() {
  return HtmlService.createTemplateFromFile('frontend')
    .evaluate()
    .setTitle(APP.TITLE)
    .addMetaTag('viewport', 'width=device-width, initial-scale=1');
}

/** 스프레드시트에 붙은 스크립트라면 메뉴를 단다(독립 스크립트에서는 호출되지 않는다). */
function onOpen() {
  try {
    SpreadsheetApp.getUi()
      .createMenu('헬스 인사이트')
      .addItem('실습 데이터 시트 채우기', 'setupData')
      .addItem('설정 점검', 'checkSetup')
      .addToUi();
  } catch (e) { /* UI 없는 실행 환경 */ }
}

/* ───────────────────────────── 스프레드시트 ───────────────────────────── */

/** 붙은 시트 → 스크립트 속성 SPREADSHEET_ID → 드라이브에서 이름 'appsscripts_test' 순서로 찾는다. */
function getSpreadsheet_() {
  let active = null;
  try { active = SpreadsheetApp.getActiveSpreadsheet(); } catch (e) { active = null; }
  if (active) return active;

  const props = PropertiesService.getScriptProperties();
  const savedId = props.getProperty('SPREADSHEET_ID');
  if (savedId) {
    try { return SpreadsheetApp.openById(savedId); } catch (e) { props.deleteProperty('SPREADSHEET_ID'); }
  }
  // 이름이 같은 공유 파일을 덮어쓰지 않도록, 실행 계정이 소유한 시트만 고른다.
  const me = Session.getEffectiveUser().getEmail();
  const files = DriveApp.getFilesByName(APP.SHEET_FILE_NAME);
  while (files.hasNext()) {
    const f = files.next();
    let owner = '';
    try { owner = f.getOwner() ? f.getOwner().getEmail() : ''; } catch (e) { owner = ''; }
    if (f.getMimeType() === MimeType.GOOGLE_SHEETS && !f.isTrashed() && (!me || owner === me)) {
      props.setProperty('SPREADSHEET_ID', f.getId());
      return SpreadsheetApp.openById(f.getId());
    }
  }
  throw new Error(`스프레드시트 '${APP.SHEET_FILE_NAME}'을(를) 찾지 못했습니다. 스크립트 속성 SPREADSHEET_ID에 시트 ID를 넣어 주세요.`);
}

/**
 * SEED 데이터셋을 appsscripts_test 에 시트로 추가(또는 같은 이름 시트만 갱신)한다.
 * 숫자가 아닌 열은 일반 텍스트(@)로 지정해 '2025-01', '36주' 같은 값이 날짜로 바뀌지 않게 한다.
 */
function setupData() {
  const lock = LockService.getScriptLock();
  lock.waitLock(30000);
  try {
    const ss = getSpreadsheet_();
    const now = new Date();
    const metaRows = [];

    // 예전 버전이 쓴 합성 자료 시트 등, 지금 SEED에 없는 hc_ 데이터 시트를 지운다(meta·log 시트는 남김).
    const keepNames = SEED.datasets.map(function (ds) { return APP.SHEET_PREFIX + ds.id; });
    ss.getSheets().forEach(function (sh) {
      const n = sh.getName();
      if (n.indexOf(APP.SHEET_PREFIX) === 0 && n.indexOf(APP.SHEET_PREFIX + '_') !== 0 && keepNames.indexOf(n) < 0 && ss.getSheets().length > 1) ss.deleteSheet(sh);
    });

    SEED.datasets.forEach(function (ds) {
      const name = APP.SHEET_PREFIX + ds.id;
      const sheet = ss.getSheetByName(name) || ss.insertSheet(name);
      sheet.clear();
      const width = ds.columns.length;
      const body = ds.rows.map(function (r) { return r.map(function (v) { return v === null ? '' : v; }); });
      const height = body.length + 1;

      sheet.getRange(1, 1, 1, width).setNumberFormat('@');
      ds.columns.forEach(function (col, c) {
        const numeric = body.every(function (r) { return r[c] === '' || typeof r[c] === 'number'; });
        if (!numeric && body.length) sheet.getRange(2, c + 1, body.length, 1).setNumberFormat('@');
      });
      sheet.getRange(1, 1, height, width).setValues([ds.columns].concat(body));
      sheet.getRange(1, 1, 1, width).setFontWeight('bold').setBackground('#eef3fb');
      sheet.setFrozenRows(1);

      const topic = ds.id.split('_')[0];
      metaRows.push([ds.id, name, topic, ds.day, ds.title, ds.kind, ds.source, ds.unit, ds.note,
        JSON.stringify(ds.chart), body.length, width, now]);
    });

    const meta = ss.getSheetByName(APP.META_SHEET) || ss.insertSheet(APP.META_SHEET);
    meta.clear();
    const header = ['id', 'sheet', 'topic', 'day', 'title', 'kind', 'source', 'unit', 'note', 'chart', 'rows', 'cols', 'updated'];
    meta.getRange(1, 1, metaRows.length + 1, header.length).setNumberFormat('@');
    meta.getRange(1, 1, metaRows.length + 1, header.length).setValues([header].concat(metaRows.map(function (r) {
      return r.map(function (v) { return v instanceof Date ? Utilities.formatDate(v, 'Asia/Seoul', 'yyyy-MM-dd HH:mm') : String(v); });
    })));
    meta.getRange(1, 1, 1, header.length).setFontWeight('bold').setBackground('#eef3fb');
    meta.setFrozenRows(1);

    CacheService.getScriptCache().remove(APP.DASH_CACHE_KEY);
    const msg = `시트 ${SEED.datasets.length}개 + ${APP.META_SHEET}를 '${ss.getName()}'에 썼습니다.`;
    Logger.log(msg);
    return msg;
  } finally {
    lock.releaseLock();
  }
}

/** 편집기에서 실행해 설정을 확인한다. API 키 값은 출력하지 않는다. */
function checkSetup() {
  const out = [];
  try { out.push('스프레드시트: ' + getSpreadsheet_().getName() + ' ✅'); } catch (e) { out.push('스프레드시트: ❌ ' + e.message); }
  try { getApiKey_(); out.push('Anthropic API 키: 스크립트 속성에서 찾음 ✅'); } catch (e) { out.push('Anthropic API 키: ❌ ' + e.message); }
  out.push('모델: ' + APP.MODEL);
  Logger.log(out.join('\n'));
  return out.join('\n');
}

/* ───────────────────────────── 대시보드 데이터 ───────────────────────────── */

/** 프런트엔드가 부르는 함수: 시트에서 데이터셋을 읽어 돌려준다(6시간 캐시). */
function getDashboard() {
  const cache = CacheService.getScriptCache();
  const hit = cache.get(APP.DASH_CACHE_KEY);
  if (hit) {
    const cached = JSON.parse(hit);
    cached.hasKey = hasApiKey_();
    return cached;
  }
  const data = readDashboard_();
  cachePut_(cache, APP.DASH_CACHE_KEY, JSON.stringify(data));
  return data;
}

function readDashboard_() {
  const ss = getSpreadsheet_();
  let meta = ss.getSheetByName(APP.META_SHEET);
  if (!meta) { setupData(); meta = ss.getSheetByName(APP.META_SHEET); }

  const metaValues = meta.getDataRange().getValues();
  const head = metaValues.shift();
  const idx = {};
  head.forEach(function (h, i) { idx[h] = i; });

  const datasets = metaValues.filter(function (r) { return r[idx.id]; }).map(function (r) {
    const sheet = ss.getSheetByName(String(r[idx.sheet]));
    let columns = [];
    let rows = [];
    if (sheet && sheet.getLastRow() > 0) {
      const values = sheet.getDataRange().getValues().map(function (row) { return row.map(cellOut_); });
      columns = values.shift().map(String);
      rows = values.filter(function (row) { return row.some(function (v) { return v !== '' && v !== null; }); });
    }
    let chart = {};
    try { chart = JSON.parse(r[idx.chart]); } catch (e) { chart = { type: 'table' }; }
    return {
      id: String(r[idx.id]), topic: String(r[idx.topic]), day: String(r[idx.day]), title: String(r[idx.title]),
      kind: String(r[idx.kind]), source: String(r[idx.source]), unit: String(r[idx.unit]), note: String(r[idx.note]),
      chart: chart, columns: columns, rows: rows, updated: String(r[idx.updated] || ''),
    };
  });

  return {
    app: { title: APP.TITLE, model: APP.MODEL, version: SEED.version, readAt: new Date().toISOString() },
    sheet: { name: ss.getName(), url: ss.getUrl() },
    topics: SEED.topics,
    datasets: datasets,
    hasKey: hasApiKey_(),
  };
}

/** CacheService 한도(키당 100KB)는 바이트 기준이다. 한글은 3바이트라 글자 수로 재면 넘칠 수 있다. 넘치면 캐시 없이 진행. */
function cachePut_(cache, key, json) {
  try {
    if (Utilities.newBlob(json).getBytes().length < 90000) cache.put(key, json, APP.CACHE_SECONDS);
  } catch (e) {
    Logger.log('캐시 저장 생략: ' + e.message);
  }
}

function cellOut_(v) {
  if (v instanceof Date) return Utilities.formatDate(v, 'Asia/Seoul', 'yyyy-MM-dd');
  if (v === '' || v === null) return null;
  return v;
}

/** 대시보드 캐시를 비운다(시트를 직접 고친 뒤 프런트엔드 '새로고침'에서 호출). */
function refreshDashboard() {
  CacheService.getScriptCache().remove(APP.DASH_CACHE_KEY);
  return getDashboard();
}

/* ───────────────────────────── Claude 인사이트 ───────────────────────────── */

function getApiKey_() {
  const props = PropertiesService.getScriptProperties().getProperties();
  for (let i = 0; i < APP.KEY_NAMES.length; i++) {
    const v = props[APP.KEY_NAMES[i]];
    if (v && String(v).trim()) return String(v).trim();
  }
  for (const name in props) {
    const v = String(props[name] || '').trim();
    if (/^sk-ant-/.test(v)) return v;
  }
  throw new Error('스크립트 속성에서 Anthropic API 키를 찾지 못했습니다(이름 예: ANTHROPIC_API_KEY).');
}

function hasApiKey_() {
  try { getApiKey_(); return true; } catch (e) { return false; }
}

const INSIGHT_SCHEMA = {
  type: 'object',
  additionalProperties: false,
  required: ['headline', 'summary', 'findings', 'cautions', 'next_actions', 'confidence'],
  properties: {
    headline: { type: 'string', description: '핵심 결론 한 문장(40자 안팎)' },
    summary: { type: 'string', description: '2~3문장 요약' },
    findings: {
      type: 'array',
      description: '근거 숫자가 있는 발견 3~5개',
      items: {
        type: 'object',
        additionalProperties: false,
        required: ['title', 'detail', 'evidence', 'dataset_id'],
        properties: {
          title: { type: 'string' },
          detail: { type: 'string' },
          evidence: { type: 'string', description: '데이터에서 직접 읽은 숫자와 계산' },
          dataset_id: { type: 'string', description: '근거 데이터셋 id' },
        },
      },
    },
    cautions: { type: 'array', items: { type: 'string' }, description: '해석상 주의점(잠정치, 덜 찬 기간, 분모·인구 보정 여부, 수집 시점 등)' },
    next_actions: { type: 'array', items: { type: 'string' }, description: '보건소·분석팀이 할 다음 행동 2~4개' },
    confidence: { type: 'string', enum: ['높음', '보통', '낮음'] },
  },
};

const SYSTEM_PROMPT = [
  '당신은 서울헬스데이터랩의 시니어 보건 데이터 분석가입니다. 보건소 담당자와 정책 실무자가 바로 쓸 수 있는 인사이트를 한국어로 씁니다.',
  '',
  '근거 규칙:',
  '- 아래 <datasets>에 있는 숫자만 근거로 씁니다. 데이터에 없는 수치, 외부 통계, 추정 인구를 만들어 내지 않습니다. 계산했다면 evidence에 계산식을 적습니다.',
  '- 모든 데이터셋은 공공기관(질병관리청, 건강보험심사평가원, 서울시, 보건복지부)이 공개한 실제 통계입니다. 출처(source)와 기준 시점을 근거와 함께 밝힙니다.',
  '- note에 적힌 주의(잠정치, 덜 찬 달, 생존 편향, 분모 차이 등)를 해석에 반영합니다. 특히 감염병 2026년 12월은 17일까지만 집계되었으므로 연간 비교에 쓰지 않습니다.',
  '- 건수와 비율(인구 10만 명당 등)을 구분합니다. 지역 비교는 비율을 우선합니다.',
  '- 질문에 데이터로 답할 수 없으면 headline에서 그렇다고 말하고, 어떤 데이터가 더 필요한지 next_actions에 적습니다.',
  '',
  '문체: 짧고 구체적으로. 숫자는 천 단위 쉼표, 비율은 소수 첫째 자리까지. 전문용어는 처음 나올 때 쉬운 말로 풀어 씁니다.',
].join('\n');

/**
 * 프런트엔드가 부르는 함수.
 * @param {{topicId: string, question: string, depth: string}} req topicId 'all'이면 전체 데이터
 */
function generateInsight(req) {
  const started = Date.now();
  req = req || {};
  const topicId = String(req.topicId || 'all');
  const depth = DEPTH_TO_EFFORT[req.depth] ? req.depth : 'standard';
  const question = String(req.question || '').trim().slice(0, APP.QUESTION_MAX_CHARS) ||
    '이 데이터에서 가장 중요한 인사이트 3~5개와 주의점을 정리해 주세요.';

  const dash = getDashboard();
  const topic = dash.topics.find(function (t) { return t.id === topicId; });
  const datasets = topicId === 'all' ? dash.datasets : dash.datasets.filter(function (d) { return d.topic === topicId; });
  if (!datasets.length) throw new Error('해당 주제의 데이터가 없습니다: ' + topicId);

  const context = buildContext_(datasets);
  const cacheKey = 'hc_ins_' + digest_([topicId, depth, question, context].join('␞'));
  const cache = CacheService.getScriptCache();
  const hit = cache.get(cacheKey);
  if (hit) {
    const cached = JSON.parse(hit);
    cached.cached = true;
    cached.elapsedMs = Date.now() - started;
    return cached;
  }

  enforceRateLimit_();
  const scope = topicId === 'all'
    ? '전체 실제 공개 통계(Day11·Day12·Day16·보건복지부)'
    : `${topic ? topic.day + ' ' + topic.title : topicId} 데이터`;

  const payload = {
    model: APP.MODEL,
    max_tokens: DEPTH_TO_MAX_TOKENS[depth] || APP.MAX_TOKENS,
    system: SYSTEM_PROMPT,
    output_config: {
      effort: DEPTH_TO_EFFORT[depth],
      format: { type: 'json_schema', schema: INSIGHT_SCHEMA },
    },
    fallbacks: 'default',
    messages: [{
      role: 'user',
      content: `<datasets scope="${scope}">\n${context}\n</datasets>\n\n<question>\n${question}\n</question>`,
    }],
  };

  let res;
  try {
    res = UrlFetchApp.fetch(APP.API_URL, {
    method: 'post',
    contentType: 'application/json',
    headers: {
      'x-api-key': getApiKey_(),
      'anthropic-version': APP.API_VERSION,
      'anthropic-beta': APP.FALLBACK_BETA,
    },
    payload: JSON.stringify(payload),
    muteHttpExceptions: true,
    timeoutSeconds: 300,
  });
  } catch (e) {
    throw new Error(/timeout|timed out|시간/i.test(e.message)
      ? '분석 시간이 길어 연결이 끊겼습니다. "빠르게"나 "표준"으로 다시 시도하거나 질문 범위를 좁혀 주세요.'
      : 'Claude API에 연결하지 못했습니다: ' + e.message);
  }

  const code = res.getResponseCode();
  let body;
  try { body = JSON.parse(res.getContentText()); } catch (e) { body = {}; }
  if (code !== 200) throw new Error(apiErrorMessage_(code, body));

  if (body.stop_reason === 'refusal') {
    throw new Error('모델이 이 요청에 답하지 않았습니다. 질문을 바꿔 다시 시도해 주세요.');
  }
  if (body.stop_reason === 'max_tokens') {
    throw new Error('답변이 길이 한도에서 끊겼습니다. 질문 범위를 좁혀 주세요.');
  }

  const text = (body.content || [])
    .filter(function (b) { return b.type === 'text'; })
    .map(function (b) { return b.text; })
    .join('');
  let insight;
  try { insight = JSON.parse(text); } catch (e) { throw new Error('응답을 해석하지 못했습니다. 다시 시도해 주세요.'); }

  const usage = body.usage || {};
  const result = {
    ok: true,
    topicId: topicId,
    question: question,
    depth: depth,
    insight: insight,
    model: body.model || APP.MODEL,
    usage: { input: usage.input_tokens || 0, output: usage.output_tokens || 0 },
    cached: false,
    elapsedMs: Date.now() - started,
    at: new Date().toISOString(),
  };
  cachePut_(cache, cacheKey, JSON.stringify(result));
  logInsight_(result);
  return result;
}

/** 데이터셋을 모델이 읽기 쉬운 CSV 블록으로 바꾼다. */
function buildContext_(datasets) {
  return datasets.map(function (d) {
    const lines = [d.columns.join(',')].concat(d.rows.map(function (r) {
      return r.map(function (v) {
        const s = v === null ? '' : String(v);
        return /[",\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s;
      }).join(',');
    }));
    const attr = s => String(s).replace(/[<>"&]/g, '');
    return [
      `<dataset id="${attr(d.id)}" day="${attr(d.day)}" kind="${attr(d.kind)}">`,
      `제목: ${d.title}`,
      `단위: ${d.unit}`,
      `출처: ${d.source}`,
      `주의: ${d.note}`,
      lines.join('\n'),
      '</dataset>',
    ].join('\n');
  }).join('\n\n');
}

function apiErrorMessage_(code, body) {
  const detail = body && body.error && body.error.message ? ` (${body.error.message})` : '';
  if (code === 401) return 'API 키가 올바르지 않습니다. 스크립트 속성의 키를 확인해 주세요.';
  if (code === 403) return 'API 키에 이 요청 권한이 없습니다.' + detail;
  if (code === 404) return '모델 또는 엔드포인트를 찾지 못했습니다.' + detail;
  if (code === 429) return '요청이 많아 잠시 제한되었습니다. 1분 뒤 다시 시도해 주세요.';
  if (code === 529 || code >= 500) return 'Claude 서버가 일시적으로 바쁩니다. 잠시 뒤 다시 시도해 주세요.';
  return `요청 오류 ${code}${detail}`;
}

function enforceRateLimit_() {
  const cache = CacheService.getScriptCache();
  const key = 'hc_rate_' + Utilities.formatDate(new Date(), 'Asia/Seoul', 'yyyyMMddHH');
  const lock = LockService.getUserLock();   // setupData 의 스크립트 잠금과 분리
  lock.waitLock(10000);
  try {
    const n = Number(cache.get(key) || 0);
    if (n >= APP.RATE_LIMIT_PER_HOUR) throw new Error(`시간당 질문 한도(${APP.RATE_LIMIT_PER_HOUR}회)를 넘었습니다. 다음 정시 이후 다시 시도해 주세요.`);
    cache.put(key, String(n + 1), 3700);
  } finally {
    lock.releaseLock();
  }
}

function logInsight_(r) {
  try {
    const ss = getSpreadsheet_();
    let sh = ss.getSheetByName(APP.LOG_SHEET);
    if (!sh) {
      sh = ss.insertSheet(APP.LOG_SHEET);
      sh.appendRow(['시각', '주제', '깊이', '질문', '핵심 결론', '모델', '입력 토큰', '출력 토큰', '소요(ms)']);
      sh.getRange(1, 1, 1, 9).setFontWeight('bold').setBackground('#eef3fb');
      sh.setFrozenRows(1);
    }
    const text = s => "'" + String(s || '');   // '=…', '+…' 등이 수식으로 실행되지 않게 텍스트로 고정
    sh.appendRow([new Date(), r.topicId, r.depth, text(r.question), text(r.insight.headline), r.model,
      r.usage.input, r.usage.output, r.elapsedMs]);
  } catch (e) {
    Logger.log('인사이트 기록 실패: ' + e.message);
  }
}

function digest_(s) {
  const bytes = Utilities.computeDigest(Utilities.DigestAlgorithm.SHA_256, s, Utilities.Charset.UTF_8);
  return Utilities.base64EncodeWebSafe(bytes).slice(0, 40);
}

/** 편집기에서 실행하는 API 연결 시험(비용 발생: 짧은 질문 1회). */
function testInsight() {
  const r = generateInsight({ topicId: 'd16', question: '최근 인플루엔자 유행 수준을 한 문단으로 알려 줘.', depth: 'quick' });
  Logger.log(JSON.stringify(r, null, 2));
}

/* ───────────────────────────── SEED (저장소 집계 결과) ─────────────────────────────
 * sesac-healthcare 저장소의 실습에서 내려받은 실제 공개 통계(Day11·Day12·Day16, 보건복지부 의료인력)만 집계한 값이다. 합성 자료는 넣지 않는다. setupData 가 이 값을 시트로 쓴다.
 * 웹앱은 시트를 읽으므로, 시트 값을 고치면 대시보드와 인사이트에 그대로 반영된다.
 */
const SEED = {"version":"2026-12-21-real","topics":[{"id":"d11","day":"Day11","title":"서울 생활 건강","icon":"city","summary":"서울 25개 구 약국·병의원 영업과 실시간 대기질"},{"id":"d12","day":"Day12","title":"HIRA 의료기관·장비","icon":"building","summary":"구별 의료기관·일요일 진료·소아청소년과·MRI와 개설 추이"},{"id":"mw","day":"보건복지부","title":"의료인력 현황","icon":"users","summary":"2015~2023 시도별 병원 종사 의사·간호사·약사 등 의료인력"},{"id":"d16","day":"Day16","title":"감염병 감시","icon":"virus","summary":"질병관리청 ILI·전수감시·수두·성홍열·쯔쯔가무시증 지역별 발생률(잠정)"}],"datasets":[{"id":"d11_gu","day":"Day11","title":"서울 25개 구 약국·병의원·대기질","kind":"공개","source":"서울 열린데이터광장 API (2026-12-14 수집)","unit":"곳·㎍/㎥","note":"지금영업 = 일요일 21시 기준","chart":{"type":"hbar","x":"구","y":["지금영업약국"]},"columns":["구","약국수","지금영업약국","병의원수","응급실운영","PM10","PM25","등급","기준"],"rows":[["강남구",527,95,3902,6,9.0,1.0,"보통","일요일 2100"],["강동구",302,69,1095,3,3.0,4.0,"보통","일요일 2100"],["강북구",159,20,543,3,7.0,4.0,"좋음","일요일 2100"],["강서구",284,55,1117,6,10.0,2.0,"좋음","일요일 2100"],["관악구",228,47,813,4,4.0,1.0,"보통","일요일 2100"],["광진구",192,50,688,2,5.0,1.0,"보통","일요일 2100"],["구로구",191,30,688,2,11.0,2.0,"보통","일요일 2100"],["금천구",142,33,426,1,6.0,2.0,"보통","일요일 2100"],["노원구",225,47,867,3,6.0,3.0,"좋음","일요일 2100"],["도봉구",123,23,427,1,8.0,5.0,"좋음","일요일 2100"],["동대문구",226,34,744,4,5.0,5.0,"보통","일요일 2100"],["동작구",197,41,718,3,5.0,2.0,"좋음","일요일 2100"],["마포구",216,72,929,1,13.0,1.0,"좋음","일요일 2100"],["서대문구",158,29,537,2,11.0,3.0,"보통","일요일 2100"],["서초구",324,52,1914,3,6.0,2.0,"보통","일요일 2100"],["성동구",161,34,576,2,3.0,1.0,"보통","일요일 2100"],["성북구",198,34,639,1,null,null,null,"일요일 2100"],["송파구",407,99,1557,3,7.0,1.0,"좋음","일요일 2100"],["양천구",191,35,787,3,0.0,0.0,null,"일요일 2100"],["영등포구",264,54,975,9,7.0,2.0,"좋음","일요일 2100"],["용산구",115,18,394,1,10.0,2.0,"보통","일요일 2100"],["은평구",230,33,810,4,9.0,1.0,"좋음","일요일 2100"],["종로구",189,31,592,5,3.0,1.0,"보통","일요일 2100"],["중구",210,83,740,2,9.0,3.0,"좋음","일요일 2100"],["중랑구",191,28,671,3,7.0,1.0,"보통","일요일 2100"]]},{"id":"d11_air","day":"Day11","title":"서울 구별 실시간 대기질","kind":"공개","source":"서울 열린데이터광장 실시간 대기환경 API","unit":"㎍/㎥","note":"2026-12-14 11시 스냅샷","chart":{"type":"hbar","x":"구","y":["PM25"]},"columns":["구","권역","PM10","PM25","통합지수","등급","측정일시"],"rows":[["도봉구","동북권",8.0,5.0,49.0,"좋음","2026-12-14 11:00:00"],["동대문구","동북권",5.0,5.0,53.0,"보통","2026-12-14 11:00:00"],["강동구","동남권",3.0,4.0,52.0,"보통","2026-12-14 11:00:00"],["강북구","동북권",7.0,4.0,49.0,"좋음","2026-12-14 11:00:00"],["중구","도심권",9.0,3.0,40.0,"좋음","2026-12-14 11:00:00"],["서대문구","서북권",11.0,3.0,52.0,"보통","2026-12-14 11:00:00"],["노원구","동북권",6.0,3.0,46.0,"좋음","2026-12-14 11:00:00"],["용산구","도심권",10.0,2.0,54.0,"보통","2026-12-14 11:00:00"],["서초구","동남권",6.0,2.0,52.0,"보통","2026-12-14 11:00:00"],["동작구","서남권",5.0,2.0,49.0,"좋음","2026-12-14 11:00:00"],["금천구","서남권",6.0,2.0,52.0,"보통","2026-12-14 11:00:00"],["강서구","서남권",10.0,2.0,38.0,"좋음","2026-12-14 11:00:00"],["영등포구","서남권",7.0,2.0,48.0,"좋음","2026-12-14 11:00:00"],["구로구","서남권",11.0,2.0,52.0,"보통","2026-12-14 11:00:00"],["종로구","도심권",3.0,1.0,53.0,"보통","2026-12-14 11:00:00"],["은평구","서북권",9.0,1.0,50.0,"좋음","2026-12-14 11:00:00"],["성동구","동북권",3.0,1.0,52.0,"보통","2026-12-14 11:00:00"],["광진구","동북권",5.0,1.0,53.0,"보통","2026-12-14 11:00:00"],["마포구","서북권",13.0,1.0,44.0,"좋음","2026-12-14 11:00:00"],["중랑구","동북권",7.0,1.0,53.0,"보통","2026-12-14 11:00:00"],["강남구","동남권",9.0,1.0,51.0,"보통","2026-12-14 11:00:00"],["관악구","서남권",4.0,1.0,53.0,"보통","2026-12-14 11:00:00"],["송파구","동남권",7.0,1.0,47.0,"좋음","2026-12-14 11:00:00"],["양천구","서남권",0.0,0.0,0.0,null,"2026-12-14 11:00:00"]]},{"id":"d12_gu","day":"Day12","title":"서울 구별 의료기관·일요일 진료·MRI","kind":"공개","source":"HIRA 전국 병의원 및 약국 현황(공공데이터포털 15051059)","unit":"곳·대","note":"2026-12-15 내려받음","chart":{"type":"hbar","x":"구","y":["MRI대수"]},"columns":["구","기관수","의원","일요일진료","야간응급실","소아청소년과","MRI대수"],"rows":[["강남구",3185,2198,40,11,247,86],["강동구",967,482,30,6,133,23],["강북구",477,241,10,3,116,8],["강서구",984,491,31,8,209,38],["관악구",719,357,20,2,127,12],["광진구",603,314,11,6,134,17],["구로구",628,312,20,2,139,16],["금천구",372,173,4,1,73,10],["노원구",767,399,22,6,125,18],["도봉구",385,176,6,2,84,6],["동대문구",646,298,23,7,123,17],["동작구",615,296,14,2,121,12],["마포구",794,436,15,0,123,11],["서대문구",460,224,12,3,82,20],["서초구",1612,991,24,5,150,39],["성동구",499,260,11,1,109,7],["성북구",563,271,16,0,108,12],["송파구",1345,691,31,8,256,50],["양천구",701,334,25,2,107,15],["영등포구",863,442,13,11,145,33],["용산구",337,175,2,2,64,3],["은평구",725,347,14,4,154,12],["종로구",477,212,7,4,53,32],["중구",622,328,11,1,59,17],["중랑구",586,280,15,3,131,18]]},{"id":"d12_open","day":"Day12","title":"연도별 개설 의료기관(상위 5개 종별)","kind":"공개","source":"HIRA 전국 병의원 및 약국 현황","unit":"곳","note":"현재 운영 중인 기관의 개설연도 — 폐업 기관은 빠짐(생존 편향) · 2026년은 12월 중순까지만","chart":{"type":"line","x":"개설연도","y":["병원","요양병원","의원","치과의원","한의원"]},"columns":["개설연도","병원","요양병원","의원","치과의원","한의원"],"rows":[["2000",23,2,808,412,256],["2001",15,10,1262,397,347],["2002",30,16,1307,488,434],["2003",40,8,1100,517,513],["2004",25,27,1008,577,418],["2005",34,38,1010,585,528],["2006",43,72,1021,608,500],["2007",53,102,947,558,501],["2008",77,83,950,549,507],["2009",54,65,839,548,448],["2010",43,55,875,605,423],["2011",59,59,932,590,473],["2012",67,72,821,549,461],["2013",66,86,957,587,516],["2014",46,84,1003,640,486],["2015",70,62,1140,634,511],["2016",64,88,1360,670,572],["2017",57,77,1315,647,533],["2018",51,62,1349,588,484],["2019",57,60,1334,567,460],["2020",58,34,1287,502,448],["2021",47,26,1429,593,448],["2022",43,24,1675,568,407],["2023",51,21,1452,524,414],["2024",47,11,1702,471,446],["2025",33,13,1550,419,415],["2026",18,1,1007,334,324]]},{"id":"mw_sido","day":"보건복지부","title":"2023 시도별 병원 종사 의료인력","kind":"공개","source":"보건복지부 병원 종사 의료인력 수_시도별(2023-12-31 기준, 공공데이터포털)","unit":"명","note":"병원(요양기관) 종사 인력 실인원 · 인구로 나누지 않은 건수라 인구가 큰 시도가 크게 나옴","chart":{"type":"hbar","x":"시도","y":["의사"]},"columns":["시도","의사","치과의사","한의사","간호사","간호조무사","의료기사","약사"],"rows":[["서울",18776,1283,828,56804,9625,16503,2046],["경기",12584,511,994,49088,16804,16572,1428],["부산",4967,183,455,21268,9996,6776,644],["대구",3527,227,230,15090,4864,4792,413],["경남",3423,270,328,15904,7429,5874,438],["인천",3074,102,259,13169,4895,4389,325],["광주",2402,263,350,10235,4130,3425,317],["대전",2187,163,192,8308,3247,3019,246],["전북",2008,163,290,8415,4598,2824,264],["경북",1827,83,206,9494,4817,2984,245],["전남",1782,78,229,8788,4175,2621,254],["충남",1676,190,159,6483,3396,2406,181],["강원",1667,157,63,6373,1674,1804,159],["충북",1255,74,111,5152,2454,2030,157],["울산",1039,54,115,5319,2093,1589,149],["제주",574,13,17,2502,346,754,55],["세종",184,15,27,933,136,205,26]]},{"id":"mw_trend","day":"보건복지부","title":"연도별 전국 병원 종사 의료인력(2015~2023)","kind":"공개","source":"보건복지부 병원 종사 의료인력 수_시도별(2023-12-31 기준, 공공데이터포털)","unit":"명","note":"17개 시도 합계 · 2015년 세종 등 일부 시도는 값이 작음","chart":{"type":"line","x":"연도","y":["의사","약사","의료기사"]},"columns":["연도","의사","간호사","간호조무사","의료기사","약사"],"rows":[["2015",55481,137181,50793,49335,4667],["2016",56827,158731,61481,57016,4760],["2017",57766,164589,63398,59616,6267],["2018",58586,173469,67486,62881,6438],["2019",60020,193043,76499,68610,6783],["2020",61180,201610,78074,75350,7186],["2021",61749,215817,81048,73936,7376],["2022",61961,228912,83102,75835,7455],["2023",62952,243325,84679,78567,7347]]},{"id":"d16_ili","day":"Day16","title":"인플루엔자 의사환자 분율(ILI) 3개 절기","kind":"공개","source":"질병관리청 감염병포털 표본감시","unit":"외래 1,000명당","note":"포털 최종 업데이트 2026-12-17 23:59 · 2026-27 절기는 50주까지(잠정) · 유행기준 2025-26=9.1, 2026-27=12.9","chart":{"type":"line","x":"주","y":["2024-25","2025-26","2026-27"],"refLines":[{"label":"2025-26 유행기준 9.1","value":9.1},{"label":"2026-27 유행기준 12.9","value":12.9}]},"columns":["주","2024-25","2025-26","2026-27"],"rows":[["36주",6.1,6.6,25.3],["37주",5.1,6.7,31.0],["38주",6.0,8.0,32.3],["39주",4.6,9.0,33.0],["40주",3.8,12.4,23.6],["41주",3.9,14.4,21.6],["42주",3.9,7.9,17.7],["43주",3.9,13.6,19.2],["44주",3.9,22.8,22.8],["45주",4.0,50.7,28.9],["46주",4.6,66.3,37.0],["47주",4.8,70.9,41.1],["48주",5.7,69.4,48.2],["49주",7.3,56.7,54.1],["50주",13.6,48.4,48.6],["51주",31.3,39.1,null],["52주",73.9,37.5,null],["1주",99.8,36.6,null],["2주",86.1,40.9,null],["3주",57.7,44.9,null],["4주",36.5,47.7,null],["5주",30.4,47.5,null],["6주",13.9,52.6,null],["7주",11.6,45.9,null],["8주",9.5,44.2,null],["9주",9.1,22.3,null],["10주",8.0,17.4,null],["11주",10.8,15.8,null],["12주",13.2,17.6,null],["13주",16.3,16.3,null],["14주",16.9,14.5,null],["15주",21.6,10.8,null],["16주",20.8,10.1,null],["17주",16.1,6.9,null],["18주",13.1,8.1,null],["19주",11.6,6.9,null],["20주",10.1,5.8,null],["21주",7.3,4.3,null],["22주",6.7,4.4,null],["23주",6.7,4.3,null],["24주",5.2,3.7,null],["25주",5.1,4.1,null],["26주",4.2,4.1,null],["27주",4.5,5.0,null],["28주",5.0,5.4,null],["29주",4.8,7.6,null],["30주",4.7,6.4,null],["31주",5.6,6.9,null],["32주",4.9,7.0,null],["33주",5.8,7.5,null],["34주",6.0,9.2,null],["35주",6.4,13.3,null]]},{"id":"d16_month","day":"Day16","title":"전수감시 감염병 월별 신고 합계","kind":"공개","source":"질병관리청 감염병포털 전수감시(67종)","unit":"건","note":"2026년 12월은 17일까지만 집계된 덜 찬 달 — 연간 비교 금지","chart":{"type":"grouped","x":"월","y":["2025","2026"]},"columns":["월","2025","2026"],"rows":[["1월",11187,9844],["2월",8260,7131],["3월",8053,8767],["4월",9991,11005],["5월",11377,11974],["6월",11707,11803],["7월",11718,10851],["8월",9239,9443],["9월",9544,8901],["10월",8709,10045],["11월",11058,11503],["12월",10796,5375]]},{"id":"d16_yoy","day":"Day16","title":"감염병별 1~11월 전년 대비 증감","kind":"공개","source":"질병관리청 감염병포털 · reports/tables/day16_yoy_jan_nov.csv","unit":"건·%","note":"덜 찬 12월을 뺀 1~11월끼리 비교","chart":{"type":"diverging","x":"감염병","y":["증감률(%)"]},"columns":["감염병","2025","2026","증감률(%)"],"rows":[["백일해",5416,364,-93.3],["말라리아",601,341,-43.3],["중증열성혈소판감소증후군(SFTS)",280,192,-31.4],["E형간염",813,568,-30.1],["유행성이하선염",6218,4838,-22.2],["신증후군출혈열",204,169,-17.2],["성홍열",11753,10374,-11.7],["C형간염",5173,4725,-8.7],["매독",2027,1889,-6.8],["폐렴구균 감염증",386,378,-2.1],["B형간염",207,216,4.3],["수두",27043,28911,6.9],["뎅기열",108,122,13.0],["카바페넴내성장내세균목(CRE) 감염증",44934,51375,14.3],["쯔쯔가무시증",2928,3361,14.8],["장출혈성대장균감염증",522,614,17.6],["레지오넬라증",573,761,32.8],["A형간염",1026,1586,54.6]]},{"id":"d16_varicella","day":"Day16","title":"수두 2025 시도별 발생률","kind":"공개","source":"질병관리청 감염병포털 주요통계(지역별)","unit":"건·10만 명당","note":"건수 순위와 발생률 순위가 크게 다름 — 지역 비교는 발생률로","chart":{"type":"hbar","x":"지역","y":["발생률"]},"columns":["지역","발생수","발생률","건수순위","발생률순위"],"rows":[["대구",1973,83.66,4,1],["제주",554,82.99,16,2],["경남",2614,81.23,3,3],["세종",292,74.62,17,4],["전남",1331,74.61,7,5],["강원",1053,69.59,10,6],["경기",8966,65.39,1,7],["경북",1556,61.77,6,8],["충북",974,61.11,11,9],["광주",852,60.85,13,10],["울산",632,57.72,15,11],["부산",1799,55.28,5,12],["대전",766,53.2,14,13],["충남",1125,52.65,9,14],["전북",876,50.58,12,15],["인천",1293,42.58,8,16],["서울",3592,38.56,2,17]]},{"id":"d16_scarlet","day":"Day16","title":"성홍열 2025 시도별 발생률","kind":"공개","source":"질병관리청 감염병포털 주요통계(지역별) · data/region_scarlet_2025_*.csv","unit":"건·10만 명당","note":"포털 원본에 머리글이 없어 시도 열 순서는 인구 역산으로 확인함 · 이름 없는 14번째 열(2025년 전부 0)은 뺌 · 지역 비교는 발생률로","chart":{"type":"hbar","x":"지역","y":["발생률"]},"columns":["지역","발생수","발생률","건수순위","발생률순위"],"rows":[["광주",576,41.14,8,1],["인천",1173,38.63,3,2],["경남",1058,32.88,4,3],["충남",691,32.34,6,4],["경기",4152,30.28,1,5],["강원",456,30.14,9,6],["대전",375,26.04,11,7],["경북",628,24.93,7,8],["충북",381,23.9,10,9],["울산",259,23.65,13,10],["부산",727,22.34,5,11],["세종",85,21.72,17,12],["제주",142,21.27,16,13],["서울",1684,18.08,2,14],["대구",308,13.06,12,15],["전남",216,12.11,14,16],["전북",202,11.66,15,17]]},{"id":"d16_tsutsu","day":"Day16","title":"쯔쯔가무시증 2025 시도별 발생률","kind":"공개","source":"질병관리청 감염병포털 주요통계(지역별) · data/region_tsutsu_2025_*.csv","unit":"건·10만 명당","note":"포털 원본에 머리글이 없어 시도 열 순서는 인구 역산으로 확인함 · 이름 없는 14번째 열(2025년 전부 0)은 뺌 · 지역 비교는 발생률로","chart":{"type":"hbar","x":"지역","y":["발생률"]},"columns":["지역","발생수","발생률","건수순위","발생률순위"],"rows":[["충남",605,28.32,1,1],["전남",421,23.6,3,2],["전북",298,17.21,5,3],["경남",504,15.66,2,4],["울산",119,10.87,11,5],["경북",260,10.32,6,6],["대전",131,9.1,8,7],["광주",124,8.86,10,8],["충북",125,7.84,9,9],["세종",25,6.39,15,10],["부산",188,5.78,7,11],["대구",77,3.27,13,12],["제주",18,2.7,17,13],["경기",330,2.41,4,14],["인천",56,1.84,14,15],["강원",19,1.26,16,16],["서울",105,1.13,12,17]]}]};
