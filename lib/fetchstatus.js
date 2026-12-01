/* 抓数子进程的成败判定。
 *
 * 事故（88c7626）：akshare 用 tqdm 画进度条，进度条写 stderr。
 * 旧代码把 stderr 一律当错误累积，于是「抓数成功」的热更新请求也回一个
 * 红色 error，页面上看起来像失败。判据只能是退出码：code === 0 即成功，
 * stderr 只在失败时作为错误信息保留。
 */
'use strict';

function statusFromExit(code, stderrTail) {
  if (code === 0) return { ok: true, error: '' };
  const tail = String(stderrTail == null ? '' : stderrTail).trim();
  return { ok: false, error: tail || ('退出码 ' + code) };
}

module.exports = { statusFromExit };
