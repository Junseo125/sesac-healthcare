/**
 * 서울헬스데이터랩 인사이트 — sesac-healthcare 실습 데이터 대시보드 (Apps Script 웹앱)
 *
 * 파일 3개로 동작한다: appsscript.json · Code.gs · frontend.html
 *
 * 처음 한 번:
 *   1) 스크립트 속성에 Anthropic API 키가 있어야 한다(ANTHROPIC_API_KEY 권장. 'sk-ant-'로 시작하는 값이면 이름이 달라도 찾는다).
 *   2) 편집기에서 setupData 를 실행 → 스프레드시트 appsscripts_test 에 hc_* 시트 24개 + hc__meta 가 추가된다.
 *      (기존 시트는 건드리지 않는다. 같은 이름의 hc_* 시트만 다시 쓴다.)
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
  DASH_CACHE_KEY: 'hc_dash_v3',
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
    cautions: { type: 'array', items: { type: 'string' }, description: '해석상 주의점(합성 여부, 잠정치, 분모 등)' },
    next_actions: { type: 'array', items: { type: 'string' }, description: '보건소·분석팀이 할 다음 행동 2~4개' },
    confidence: { type: 'string', enum: ['높음', '보통', '낮음'] },
  },
};

const SYSTEM_PROMPT = [
  '당신은 서울헬스데이터랩의 시니어 보건 데이터 분석가입니다. 보건소 담당자와 정책 실무자가 바로 쓸 수 있는 인사이트를 한국어로 씁니다.',
  '',
  '근거 규칙:',
  '- 아래 <datasets>에 있는 숫자만 근거로 씁니다. 데이터에 없는 수치, 외부 통계, 추정 인구를 만들어 내지 않습니다. 계산했다면 evidence에 계산식을 적습니다.',
  '- 각 데이터셋의 kind가 "합성"이면 수업용 가짜 자료입니다. 실제 현황처럼 단정하지 말고, 그 사실을 cautions에 적습니다. "공개"는 공공기관의 실제 통계입니다.',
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
    ? '전체 실습(Day07~Day16) 데이터'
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
 * sesac-healthcare 저장소의 Day07~Day16 산출물을 집계한 값이다. setupData 가 이 값을 시트로 쓴다.
 * 웹앱은 시트를 읽으므로, 시트 값을 고치면 대시보드와 인사이트에 그대로 반영된다.
 */
const SEED = {"version":"2026-12-21","topics":[{"id":"d07","day":"Day07","title":"방문검진 판정","icon":"heart","summary":"보건소 방문검진 2,000명의 혈압·BMI·공복혈당 판정"},{"id":"d08","day":"Day08","title":"지역 의료자원·응급실","icon":"map","summary":"시군구 229곳 인구 10만 명당 의료자원과 응급실 방문 패턴"},{"id":"d10","day":"Day10","title":"보건소 진료기록","icon":"clipboard","summary":"진료 6,000건의 월별 추이·진료과·상병·연령 구조"},{"id":"d11","day":"Day11","title":"서울 생활 건강","icon":"city","summary":"서울 25개 구 약국·병의원 영업과 실시간 대기질"},{"id":"d12","day":"Day12","title":"HIRA 의료기관·장비","icon":"building","summary":"구별 의료기관·일요일 진료·소아청소년과·MRI와 개설 추이"},{"id":"d13","day":"Day13","title":"데이터 정제","icon":"broom","summary":"더러운 검진 기록을 R01~R10 규칙으로 정제한 전후 비교"},{"id":"d14","day":"Day14","title":"품질 게이트","icon":"shield","summary":"매일 들어오는 검사 결과 파일의 품질 검사와 보고 누락"},{"id":"d16","day":"Day16","title":"감염병 감시","icon":"virus","summary":"질병관리청 ILI·전수감시·지역별 발생률(잠정)"}],"datasets":[{"id":"d07_bp","day":"Day07","title":"방문검진 혈압 단계 분포","kind":"합성","source":"data/synthetic/day07_visits_2000.csv · hc.vitals.classify_bp","unit":"명","note":"2022 고혈압 진료지침 분류, 수축기·이완기 중 높은 단계","chart":{"type":"bar","x":"혈압단계","y":["인원"]},"columns":["혈압단계","인원"],"rows":[["정상혈압",184],["주의혈압",299],["고혈압 전단계",587],["고혈압 1기",792],["고혈압 2기",125],["판정불가",13]]},{"id":"d07_age_bp","day":"Day07","title":"연령대 × 혈압 단계","kind":"합성","source":"data/synthetic/day07_visits_2000.csv","unit":"명","note":"연령대별 인원 교차표","chart":{"type":"stacked","ordinal":true,"x":"연령대","y":["정상혈압","주의혈압","고혈압 전단계","고혈압 1기","고혈압 2기","판정불가"]},"columns":["연령대","정상혈압","주의혈압","고혈압 전단계","고혈압 1기","고혈압 2기","판정불가"],"rows":[["40대",19,26,39,20,4,1],["50대",72,68,119,114,9,1],["60대",59,106,206,221,33,6],["70대",28,80,180,328,56,4],["80대",6,19,43,109,23,1]]},{"id":"d07_dong","day":"Day07","title":"동별 방문검진 요약","kind":"합성","source":"data/synthetic/day07_visits_2000.csv","unit":"명·mmHg·mg/dL","note":"고혈압비율 = 고혈압 1기+2기","chart":{"type":"bar","x":"동","y":["고혈압비율(%)"]},"columns":["동","인원","평균연령","평균수축기","평균혈당","고혈압비율(%)"],"rows":[["가람동",424,66.58,136.32,104.45,43.63],["나래동",411,66.33,136.08,105.23,41.61],["다솜동",364,67.04,138.15,105.02,48.63],["라온동",406,67.52,137.96,104.58,50.74],["마루동",395,66.95,136.94,102.98,45.06]]},{"id":"d07_bmi_fpg","day":"Day07","title":"BMI 분류 × 공복혈당 분류","kind":"합성","source":"data/synthetic/day07_visits_2000.csv","unit":"명","note":"대한비만학회 BMI 기준 · 공복혈당 정상/공복혈당장애/당뇨 의심","chart":{"type":"stacked","ordinal":true,"x":"BMI분류","y":["정상","공복혈당장애","당뇨병 범위"]},"columns":["BMI분류","정상","공복혈당장애","당뇨병 범위"],"rows":[["저체중",56,19,8],["정상",369,227,53],["비만 전단계",226,218,53],["1단계 비만",228,402,78],["2단계 비만",10,36,9],["3단계 비만",0,1,0],["판정불가",2,4,1]]},{"id":"d08_sido","day":"Day08","title":"시도별 인구 10만 명당 의료자원","kind":"합성","source":"reports/tables/day08_region_summary.csv","unit":"곳·명/10만 명","note":"합성 대체본 — 시군구 이름·숫자는 가짜","chart":{"type":"hbar","x":"시도","y":["의사_10만명당"]},"columns":["시도","시군구수","기관수","의사수","인구","기관_10만명당","의사_10만명당"],"rows":[["인천",10,1996,7579,2880556,69.29,263.11],["서울",25,4345,13666,7141138,60.84,191.37],["경기",31,5696,15879,8883479,64.12,178.75],["부산",16,3214,10058,5791242,55.5,173.68],["경남",18,1972,6447,4282714,46.05,150.54],["경북",22,1458,4294,2856277,51.05,150.34],["대전",5,872,2401,1652505,52.77,145.29],["강원",18,1887,4614,3773659,50.0,122.27],["대구",9,1748,4299,3623662,48.24,118.64],["울산",5,765,1719,1509908,50.67,113.85],["충남",15,1284,2712,2401875,53.46,112.91],["충북",11,1074,2118,2020804,53.15,104.81],["세종",1,202,480,470395,42.94,102.04],["전북",14,693,1517,1497437,46.28,101.31],["전남",22,2009,4255,4375001,45.92,97.26],["광주",5,683,1389,1435300,47.59,96.77],["제주",2,102,178,238629,42.74,74.59]]},{"id":"d08_extremes","day":"Day08","title":"의사 10만 명당 상·하위 10개 시군구","kind":"합성","source":"reports/tables/day08_region_summary.csv","unit":"명/10만 명","note":"합성 대체본","chart":{"type":"table"},"columns":["구분","시도","시군구","기관수","의사수","인구","의사_10만명당"],"rows":[["상위","인천","푸른구",110,1300,217777,596.9],["상위","인천","새봄구",178,1136,227344,499.7],["상위","경기","물결시",114,821,166326,493.6],["상위","경기","아라시",174,1315,273400,481.0],["상위","경북","푸른시",22,256,56202,455.5],["상위","서울","나래구",97,958,220680,434.1],["상위","부산","한결구",187,1243,289963,428.7],["상위","부산","별빛구",62,628,147539,425.7],["상위","경기","늘봄시",297,1423,354162,401.8],["상위","서울","별빛구",112,638,174835,364.9],["하위","대구","한결구",77,127,259714,48.9],["하위","충북","가람군",17,24,48881,49.1],["하위","전북","새봄시",60,88,166240,52.9],["하위","충남","누리군",18,30,56167,53.4],["하위","경북","보람군",25,34,62320,54.6],["하위","전북","솔빛시",121,204,371269,54.9],["하위","전북","새솔군",27,41,73526,55.8],["하위","대구","나래구",179,286,506562,56.5],["하위","전남","다온군",10,14,23712,59.0],["하위","대구","아라구",75,145,245634,59.0]]},{"id":"d08_er_month","day":"Day08","title":"응급실 월별 방문","kind":"합성","source":"data/synthetic/day08_er_visits_synth.csv","unit":"건·원","note":"2026년 합성 응급실 방문 기록","chart":{"type":"line","x":"월","y":["방문수"]},"columns":["월","방문수","평균진료비"],"rows":[["1월",1195,94815.57],["2월",1069,97034.09],["3월",1077,98661.53],["4월",1084,90373.91],["5월",1105,97360.3],["6월",988,92721.42],["7월",1032,93069.86],["8월",1071,89942.14],["9월",1026,95391.45],["10월",1090,91427.91],["11월",1007,94709.82],["12월",1121,89740.11]]},{"id":"d08_er_hour","day":"Day08","title":"응급실 시간대별 방문","kind":"합성","source":"data/synthetic/day08_er_visits_synth.csv","unit":"건","note":"내원 시각 기준","chart":{"type":"bar","x":"시","y":["방문수"]},"columns":["시","방문수"],"rows":[["0시",292],["1시",219],["2시",201],["3시",215],["4시",211],["5시",309],["6시",393],["7시",522],["8시",600],["9시",605],["10시",589],["11시",590],["12시",637],["13시",614],["14시",617],["15시",640],["16시",607],["17시",737],["18시",750],["19시",846],["20시",826],["21시",704],["22시",602],["23시",539]]},{"id":"d10_month","day":"Day10","title":"보건소 월별 진료 건수","kind":"합성","source":"data/synthetic/day10_visits.csv","unit":"건·명","note":"2025-01 ~ 2026-11","chart":{"type":"line","x":"연월","y":["진료건수"]},"columns":["연월","진료건수","환자수"],"rows":[["2025-01",261,240],["2025-02",236,226],["2025-03",279,261],["2025-04",277,253],["2025-05",257,241],["2025-06",275,259],["2025-07",234,222],["2025-08",285,257],["2025-09",261,237],["2025-10",274,256],["2025-11",256,235],["2025-12",281,261],["2026-01",236,217],["2026-02",241,223],["2026-03",262,246],["2026-04",269,251],["2026-05",244,227],["2026-06",247,228],["2026-07",275,254],["2026-08",266,245],["2026-09",270,254],["2026-10",260,244],["2026-11",254,237]]},{"id":"d10_dept","day":"Day10","title":"진료과별 진료 건수","kind":"합성","source":"data/synthetic/day10_visits.csv · codes_dept.csv","unit":"건","note":"HIRA 진료과목 코드","chart":{"type":"hbar","x":"진료과","y":["건수"]},"columns":["진료과","건수"],"rows":[["내과",2374],["가정의학과",1348],["일반의",616],["정형외과",453],["이비인후과",339],["소아청소년과",310],["재활의학과",246],["정신건강의학과",152],["1",108],["0",23],["5",22],["3",6],["99",3]]},{"id":"d10_dx","day":"Day10","title":"상병 상위 12","kind":"합성","source":"data/synthetic/day10_visits.csv · codes_kcd8_sample.csv","unit":"건","note":"KCD-8 상병코드","chart":{"type":"hbar","x":"상병명","y":["건수"]},"columns":["상병코드","상병명","건수"],"rows":[["I10.9","기타 및 상세불명의 원발성 고혈압",1235],["E11.9","합병증을 동반하지 않은 2형 당뇨병",679],["J00","급성 비인두염[감기]",473],["E78.5","상세불명의 고지질혈증",421],["M54.5","요통",355],["K21.9","식도염을 동반하지 않은 위-식도역류병",252],["J20.9","상세불명의 급성 기관지염",240],["E78.0","순수 고콜레스테롤혈증",228],["K29.7","상세불명의 위염",223],["J30.4","상세불명의 앨러지비염",203],["M54.4","좌골신경통을 동반한 요통",187],["M54.2","경추통",166]]},{"id":"d10_age_sex","day":"Day10","title":"연령대·성별 진료 건수","kind":"합성","source":"data/synthetic/day10_visits.csv","unit":"건","note":"80대 = 80세 이상","chart":{"type":"grouped","x":"연령대","y":["여","남"]},"columns":["연령대","여","남"],"rows":[["0대",109,81],["10대",66,56],["20대",93,100],["30대",284,261],["40대",496,358],["50대",650,512],["60대",773,665],["70대",555,440],["80대",274,227]]},{"id":"d11_gu","day":"Day11","title":"서울 25개 구 약국·병의원·대기질","kind":"공개","source":"서울 열린데이터광장 API (2026-12-14 수집)","unit":"곳·㎍/㎥","note":"지금영업 = 일요일 21시 기준","chart":{"type":"hbar","x":"구","y":["지금영업약국"]},"columns":["구","약국수","지금영업약국","병의원수","응급실운영","PM10","PM25","등급","기준"],"rows":[["강남구",527,95,3902,6,9.0,1.0,"보통","일요일 2100"],["강동구",302,69,1095,3,3.0,4.0,"보통","일요일 2100"],["강북구",159,20,543,3,7.0,4.0,"좋음","일요일 2100"],["강서구",284,55,1117,6,10.0,2.0,"좋음","일요일 2100"],["관악구",228,47,813,4,4.0,1.0,"보통","일요일 2100"],["광진구",192,50,688,2,5.0,1.0,"보통","일요일 2100"],["구로구",191,30,688,2,11.0,2.0,"보통","일요일 2100"],["금천구",142,33,426,1,6.0,2.0,"보통","일요일 2100"],["노원구",225,47,867,3,6.0,3.0,"좋음","일요일 2100"],["도봉구",123,23,427,1,8.0,5.0,"좋음","일요일 2100"],["동대문구",226,34,744,4,5.0,5.0,"보통","일요일 2100"],["동작구",197,41,718,3,5.0,2.0,"좋음","일요일 2100"],["마포구",216,72,929,1,13.0,1.0,"좋음","일요일 2100"],["서대문구",158,29,537,2,11.0,3.0,"보통","일요일 2100"],["서초구",324,52,1914,3,6.0,2.0,"보통","일요일 2100"],["성동구",161,34,576,2,3.0,1.0,"보통","일요일 2100"],["성북구",198,34,639,1,null,null,null,"일요일 2100"],["송파구",407,99,1557,3,7.0,1.0,"좋음","일요일 2100"],["양천구",191,35,787,3,0.0,0.0,null,"일요일 2100"],["영등포구",264,54,975,9,7.0,2.0,"좋음","일요일 2100"],["용산구",115,18,394,1,10.0,2.0,"보통","일요일 2100"],["은평구",230,33,810,4,9.0,1.0,"좋음","일요일 2100"],["종로구",189,31,592,5,3.0,1.0,"보통","일요일 2100"],["중구",210,83,740,2,9.0,3.0,"좋음","일요일 2100"],["중랑구",191,28,671,3,7.0,1.0,"보통","일요일 2100"]]},{"id":"d11_air","day":"Day11","title":"서울 구별 실시간 대기질","kind":"공개","source":"서울 열린데이터광장 실시간 대기환경 API","unit":"㎍/㎥","note":"2026-12-14 11시 스냅샷","chart":{"type":"hbar","x":"구","y":["PM25"]},"columns":["구","권역","PM10","PM25","통합지수","등급","측정일시"],"rows":[["도봉구","동북권",8.0,5.0,49.0,"좋음","2026-12-14 11:00:00"],["동대문구","동북권",5.0,5.0,53.0,"보통","2026-12-14 11:00:00"],["강동구","동남권",3.0,4.0,52.0,"보통","2026-12-14 11:00:00"],["강북구","동북권",7.0,4.0,49.0,"좋음","2026-12-14 11:00:00"],["중구","도심권",9.0,3.0,40.0,"좋음","2026-12-14 11:00:00"],["서대문구","서북권",11.0,3.0,52.0,"보통","2026-12-14 11:00:00"],["노원구","동북권",6.0,3.0,46.0,"좋음","2026-12-14 11:00:00"],["용산구","도심권",10.0,2.0,54.0,"보통","2026-12-14 11:00:00"],["서초구","동남권",6.0,2.0,52.0,"보통","2026-12-14 11:00:00"],["동작구","서남권",5.0,2.0,49.0,"좋음","2026-12-14 11:00:00"],["금천구","서남권",6.0,2.0,52.0,"보통","2026-12-14 11:00:00"],["강서구","서남권",10.0,2.0,38.0,"좋음","2026-12-14 11:00:00"],["영등포구","서남권",7.0,2.0,48.0,"좋음","2026-12-14 11:00:00"],["구로구","서남권",11.0,2.0,52.0,"보통","2026-12-14 11:00:00"],["종로구","도심권",3.0,1.0,53.0,"보통","2026-12-14 11:00:00"],["은평구","서북권",9.0,1.0,50.0,"좋음","2026-12-14 11:00:00"],["성동구","동북권",3.0,1.0,52.0,"보통","2026-12-14 11:00:00"],["광진구","동북권",5.0,1.0,53.0,"보통","2026-12-14 11:00:00"],["마포구","서북권",13.0,1.0,44.0,"좋음","2026-12-14 11:00:00"],["중랑구","동북권",7.0,1.0,53.0,"보통","2026-12-14 11:00:00"],["강남구","동남권",9.0,1.0,51.0,"보통","2026-12-14 11:00:00"],["관악구","서남권",4.0,1.0,53.0,"보통","2026-12-14 11:00:00"],["송파구","동남권",7.0,1.0,47.0,"좋음","2026-12-14 11:00:00"],["양천구","서남권",0.0,0.0,0.0,null,"2026-12-14 11:00:00"]]},{"id":"d12_gu","day":"Day12","title":"서울 구별 의료기관·일요일 진료·MRI","kind":"공개","source":"HIRA 전국 병의원 및 약국 현황(공공데이터포털 15051059)","unit":"곳·대","note":"2026-12-15 내려받음","chart":{"type":"hbar","x":"구","y":["MRI대수"]},"columns":["구","기관수","의원","일요일진료","야간응급실","소아청소년과","MRI대수"],"rows":[["강남구",3185,2198,40,11,247,86],["강동구",967,482,30,6,133,23],["강북구",477,241,10,3,116,8],["강서구",984,491,31,8,209,38],["관악구",719,357,20,2,127,12],["광진구",603,314,11,6,134,17],["구로구",628,312,20,2,139,16],["금천구",372,173,4,1,73,10],["노원구",767,399,22,6,125,18],["도봉구",385,176,6,2,84,6],["동대문구",646,298,23,7,123,17],["동작구",615,296,14,2,121,12],["마포구",794,436,15,0,123,11],["서대문구",460,224,12,3,82,20],["서초구",1612,991,24,5,150,39],["성동구",499,260,11,1,109,7],["성북구",563,271,16,0,108,12],["송파구",1345,691,31,8,256,50],["양천구",701,334,25,2,107,15],["영등포구",863,442,13,11,145,33],["용산구",337,175,2,2,64,3],["은평구",725,347,14,4,154,12],["종로구",477,212,7,4,53,32],["중구",622,328,11,1,59,17],["중랑구",586,280,15,3,131,18]]},{"id":"d12_open","day":"Day12","title":"연도별 개설 의료기관(상위 5개 종별)","kind":"공개","source":"HIRA 전국 병의원 및 약국 현황","unit":"곳","note":"현재 운영 중인 기관의 개설연도 — 폐업 기관은 빠짐(생존 편향) · 2026년은 12월 중순까지만","chart":{"type":"line","x":"개설연도","y":["병원","요양병원","의원","치과의원","한의원"]},"columns":["개설연도","병원","요양병원","의원","치과의원","한의원"],"rows":[["2000",23,2,808,412,256],["2001",15,10,1262,397,347],["2002",30,16,1307,488,434],["2003",40,8,1100,517,513],["2004",25,27,1008,577,418],["2005",34,38,1010,585,528],["2006",43,72,1021,608,500],["2007",53,102,947,558,501],["2008",77,83,950,549,507],["2009",54,65,839,548,448],["2010",43,55,875,605,423],["2011",59,59,932,590,473],["2012",67,72,821,549,461],["2013",66,86,957,587,516],["2014",46,84,1003,640,486],["2015",70,62,1140,634,511],["2016",64,88,1360,670,572],["2017",57,77,1315,647,533],["2018",51,62,1349,588,484],["2019",57,60,1334,567,460],["2020",58,34,1287,502,448],["2021",47,26,1429,593,448],["2022",43,24,1675,568,407],["2023",51,21,1452,524,414],["2024",47,11,1702,471,446],["2025",33,13,1550,419,415],["2026",18,1,1007,334,324]]},{"id":"d13_before_after","day":"Day13","title":"정제 전후 지표 비교","kind":"합성","source":"reports/tables/day13_before_after.csv","unit":"—","note":"정제 규칙 R01~R10 적용","chart":{"type":"table"},"columns":["지표","정제 전","정제 후"],"rows":[["행 수",3182.0,3140.0],["동 그룹 수",25.0,5.0],["성별 표기 수",11.0,2.0],["공복혈당 평균",107.2,103.4],["공복혈당 최댓값",999.0,207.0],["체중 최댓값",695.0,103.8],["BMI 평균",1015.8,24.0],["당뇨 의심 비율(%)",8.3,8.0]]},{"id":"d13_dong","day":"Day13","title":"동별 보낸 건수 vs 정제 후","kind":"합성","source":"reports/tables/day13_dong_compare.csv","unit":"건","note":"차이 = 정제 후 − 보냄 (음수 = 정제 후 줄어든 건수)","chart":{"type":"grouped","x":"동","y":["보냄","정제 후"]},"columns":["동","보냄","정제 후","차이"],"rows":[["가람동",773,773,0],["나래동",673,673,0],["다솜동",604,604,0],["라온동",627,567,-60],["마루동",523,523,0]]},{"id":"d13_problems","day":"Day13","title":"원본에서 찾은 문제 유형","kind":"합성","source":"reports/day13_problem_scan.csv","unit":"행","note":"정제 전 스캔 결과","chart":{"type":"hbar","x":"내용","y":["행수"]},"columns":["유형","내용","행수"],"rows":[["중복","모든 칸이 같은 행",36],["중복","번호만 같고 값이 다른 행",6],["표기","동 이름이 정답 5개와 다른 행",96],["표기","성별이 M/F 가 아닌 행",167],["이상값","age 범위(19~110) 밖",4],["형식","height_cm 숫자 아님",7],["이상값","height_cm 범위(120~210) 밖",13],["숨은 결측","weight_kg 빈칸·-·모름·N/A·999",7],["형식","weight_kg 숫자 아님",16],["이상값","weight_kg 범위(25~250) 밖",7],["숨은 결측","sbp 빈칸·-·모름·N/A·999",19],["형식","sbp 숫자 아님",16],["숨은 결측","fpg 빈칸·-·모름·N/A·999",75],["이상값","수축기 < 이완기",9],["형식","날짜가 YYYY-MM-DD 가 아님",130]]},{"id":"d14_gate","day":"Day14","title":"일별 접수 파일 품질 게이트 결과","kind":"합성","source":"reports/quality/ · data/synthetic/day14/truth_daily.csv","unit":"행·건","note":"게이트를 통과한 날만 양성 수가 보고됨 — 차단일의 양성은 보고에서 빠짐","chart":{"type":"grouped","x":"접수일","y":["실제양성","보고양성"]},"columns":["접수일","행수","실제양성","게이트","보고양성","행수검사"],"rows":[["2026-12-10",2480,173,"통과",173.0,"OK"],["2026-12-11",2390,153,"차단",null,"OK"],["2026-12-12",1310,96,"통과",96.0,"OK"],["2026-12-13",1180,95,"차단",null,"OK"],["2026-12-14",2720,231,"차단",null,"OK"],["2026-12-15",2613,239,"차단",null,"ALARM"],["2026-12-16",2560,287,"차단",null,"ALARM"]]},{"id":"d16_ili","day":"Day16","title":"인플루엔자 의사환자 분율(ILI) 3개 절기","kind":"공개","source":"질병관리청 감염병포털 표본감시","unit":"외래 1,000명당","note":"포털 최종 업데이트 2026-12-17 23:59 · 2026-27 절기는 50주까지(잠정) · 유행기준 2025-26=9.1, 2026-27=12.9","chart":{"type":"line","x":"주","y":["2024-25","2025-26","2026-27"],"refLines":[{"label":"2025-26 유행기준 9.1","value":9.1},{"label":"2026-27 유행기준 12.9","value":12.9}]},"columns":["주","2024-25","2025-26","2026-27"],"rows":[["36주",6.1,6.6,25.3],["37주",5.1,6.7,31.0],["38주",6.0,8.0,32.3],["39주",4.6,9.0,33.0],["40주",3.8,12.4,23.6],["41주",3.9,14.4,21.6],["42주",3.9,7.9,17.7],["43주",3.9,13.6,19.2],["44주",3.9,22.8,22.8],["45주",4.0,50.7,28.9],["46주",4.6,66.3,37.0],["47주",4.8,70.9,41.1],["48주",5.7,69.4,48.2],["49주",7.3,56.7,54.1],["50주",13.6,48.4,48.6],["51주",31.3,39.1,null],["52주",73.9,37.5,null],["1주",99.8,36.6,null],["2주",86.1,40.9,null],["3주",57.7,44.9,null],["4주",36.5,47.7,null],["5주",30.4,47.5,null],["6주",13.9,52.6,null],["7주",11.6,45.9,null],["8주",9.5,44.2,null],["9주",9.1,22.3,null],["10주",8.0,17.4,null],["11주",10.8,15.8,null],["12주",13.2,17.6,null],["13주",16.3,16.3,null],["14주",16.9,14.5,null],["15주",21.6,10.8,null],["16주",20.8,10.1,null],["17주",16.1,6.9,null],["18주",13.1,8.1,null],["19주",11.6,6.9,null],["20주",10.1,5.8,null],["21주",7.3,4.3,null],["22주",6.7,4.4,null],["23주",6.7,4.3,null],["24주",5.2,3.7,null],["25주",5.1,4.1,null],["26주",4.2,4.1,null],["27주",4.5,5.0,null],["28주",5.0,5.4,null],["29주",4.8,7.6,null],["30주",4.7,6.4,null],["31주",5.6,6.9,null],["32주",4.9,7.0,null],["33주",5.8,7.5,null],["34주",6.0,9.2,null],["35주",6.4,13.3,null]]},{"id":"d16_month","day":"Day16","title":"전수감시 감염병 월별 신고 합계","kind":"공개","source":"질병관리청 감염병포털 전수감시(67종)","unit":"건","note":"2026년 12월은 17일까지만 집계된 덜 찬 달 — 연간 비교 금지","chart":{"type":"grouped","x":"월","y":["2025","2026"]},"columns":["월","2025","2026"],"rows":[["1월",11187,9844],["2월",8260,7131],["3월",8053,8767],["4월",9991,11005],["5월",11377,11974],["6월",11707,11803],["7월",11718,10851],["8월",9239,9443],["9월",9544,8901],["10월",8709,10045],["11월",11058,11503],["12월",10796,5375]]},{"id":"d16_yoy","day":"Day16","title":"감염병별 1~11월 전년 대비 증감","kind":"공개","source":"질병관리청 감염병포털 · reports/tables/day16_yoy_jan_nov.csv","unit":"건·%","note":"덜 찬 12월을 뺀 1~11월끼리 비교","chart":{"type":"diverging","x":"감염병","y":["증감률(%)"]},"columns":["감염병","2025","2026","증감률(%)"],"rows":[["백일해",5416,364,-93.3],["말라리아",601,341,-43.3],["중증열성혈소판감소증후군(SFTS)",280,192,-31.4],["E형간염",813,568,-30.1],["유행성이하선염",6218,4838,-22.2],["신증후군출혈열",204,169,-17.2],["성홍열",11753,10374,-11.7],["C형간염",5173,4725,-8.7],["매독",2027,1889,-6.8],["폐렴구균 감염증",386,378,-2.1],["B형간염",207,216,4.3],["수두",27043,28911,6.9],["뎅기열",108,122,13.0],["카바페넴내성장내세균목(CRE) 감염증",44934,51375,14.3],["쯔쯔가무시증",2928,3361,14.8],["장출혈성대장균감염증",522,614,17.6],["레지오넬라증",573,761,32.8],["A형간염",1026,1586,54.6]]},{"id":"d16_varicella","day":"Day16","title":"수두 2025 시도별 발생률","kind":"공개","source":"질병관리청 감염병포털 주요통계(지역별)","unit":"건·10만 명당","note":"건수 순위와 발생률 순위가 크게 다름 — 지역 비교는 발생률로","chart":{"type":"hbar","x":"지역","y":["발생률"]},"columns":["지역","발생수","발생률","건수순위","발생률순위"],"rows":[["대구",1973,83.66,4,1],["제주",554,82.99,16,2],["경남",2614,81.23,3,3],["세종",292,74.62,17,4],["전남",1331,74.61,7,5],["강원",1053,69.59,10,6],["경기",8966,65.39,1,7],["경북",1556,61.77,6,8],["충북",974,61.11,11,9],["광주",852,60.85,13,10],["울산",632,57.72,15,11],["부산",1799,55.28,5,12],["대전",766,53.2,14,13],["충남",1125,52.65,9,14],["전북",876,50.58,12,15],["인천",1293,42.58,8,16],["서울",3592,38.56,2,17]]}]};
