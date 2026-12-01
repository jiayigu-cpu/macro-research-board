/* P23 的属性测试（Node 侧）。
 *
 * 事故：akshare 用 tqdm 画进度条，进度条写 stderr；旧代码把 stderr 一律当错误，
 * 于是「抓数成功」的热更新也回一个红色报错。
 * 属性：成败只由退出码决定 —— code===0 必须没有错误，code!==0 必须有错误。
 */
'use strict';

const { statusFromExit } = require('../../lib/fetchstatus');

let n = 0;
const fail = [];

function ok(cond, msg) {
  n += 1;
  if (!cond) fail.push(msg);
}

function randInt(a, b) { return a + Math.floor(Math.random() * (b - a + 1)); }

const NOISE = [
  '',
  '  0%|          | 0/57 [00:00<?, ?it/s]',
  '\r 35%|███▌      | 20/57 [00:12<00:22,  1.66it/s]\r100%|██████████| 57/57 [00:31<00:00,  1.81it/s]',
  'Warning: FutureWarning: the behavior of DatetimeProperties.to_pydatetime is deprecated',
  'Traceback (most recent call last):\n  File "fetch_data.py", line 1\nKeyError: x',
  '   \n\t\n',
];

// 1) 固定样本：退出码 0 一律成功
for (const s of NOISE) {
  const r = statusFromExit(0, s);
  ok(r.ok === true, 'code=0 应为成功，实际 ' + JSON.stringify(r));
  ok(r.error === '', 'code=0 不应留下错误信息，实际 ' + JSON.stringify(r.error));
}

// 2) 固定样本：非 0 一律失败且带原因
for (const code of [1, 2, 127, 130, -1, null, undefined]) {
  for (const s of NOISE) {
    const r = statusFromExit(code, s);
    ok(r.ok === false, 'code=' + code + ' 应为失败');
    ok(typeof r.error === 'string' && r.error.length > 0,
       'code=' + code + ' 必须给出错误信息，实际 ' + JSON.stringify(r.error));
  }
}

// 3) 随机：成功路径不受任何 stderr 内容影响
for (let i = 0; i < 2000; i++) {
  const len = randInt(0, 200);
  let s = '';
  for (let j = 0; j < len; j++) s += String.fromCharCode(randInt(1, 126));
  const r = statusFromExit(0, s);
  ok(r.error === '', 'code=0 但 error 非空：' + JSON.stringify(s.slice(0, 40)));
  ok(r.ok === true, 'code=0 但 ok=false');
}

// 4) 随机：失败路径的错误信息必须非空，且优先用 stderr 原文
for (let i = 0; i < 2000; i++) {
  const code = randInt(1, 255);
  const blank = Math.random() < 0.3;
  const s = blank ? '   \n\t ' : 'err-' + randInt(0, 9999);
  const r = statusFromExit(code, s);
  ok(r.ok === false, 'code=' + code + ' 应为失败');
  ok(r.error.length > 0, 'code=' + code + ' 的错误信息为空');
  if (blank) ok(r.error === '退出码 ' + code, 'stderr 全是空白时应回落到退出码，实际 ' + r.error);
  else ok(r.error === s.trim(), '应保留 stderr 原文');
}

// 5) 幂等：同一个输入调两次结果一致（不读全局状态）
for (let i = 0; i < 200; i++) {
  const code = randInt(0, 3);
  const s = 'x'.repeat(randInt(0, 50));
  const a = statusFromExit(code, s);
  const b = statusFromExit(code, s);
  ok(JSON.stringify(a) === JSON.stringify(b), '同一输入两次结果不同');
}

if (fail.length) {
  console.error('P23 属性失败 ' + fail.length + ' / ' + n);
  for (const f of fail.slice(0, 8)) console.error('  - ' + f);
  process.exit(1);
}
console.log('P23 通过 ' + n + ' 项断言');
