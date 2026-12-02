/*
 * 匠联到家 · 云服务接入桥
 * 职责：把宣传站的公开表单（入驻申请 / 需求提交 / 预警登记）真实写入云数据库。
 * 设计：
 *  - 单一共享客户端，从 window.CLOUD_CONFIG（publicConfig）初始化，endpoint 必传。
 *  - 在 document 捕获阶段拦截 submit，抢在页面原有“演示 toast”处理器之前执行，
 *    因此无需改动任何页面的业务脚本。
 *  - 表：join_applications / contact_requests / service_alerts
 *  - 安全：这三张表仅开放 anon INSERT（RLS），不开放读；前端不传 owner_id。
 *  - 失败路径：网络失败 / 权限不足 / 配额耗尽均有明确提示，绝不假装提交成功。
 */
(function () {
  'use strict';

  var cfg = window.CLOUD_CONFIG;
  var cloud = null;
  var ready = false;

  function toast(msg, type) {
    if (typeof window.showToast === 'function') {
      window.showToast(msg, type || 'success');
      return;
    }
    var t = document.getElementById('toast');
    if (!t) { window.alert(msg); return; }
    t.textContent = msg;
    t.classList.add('show');
    clearTimeout(t._timer);
    t._timer = setTimeout(function () { t.classList.remove('show'); }, 3200);
  }

  // 初始化 SDK：CDN IIFE 暴露全局 WorkBuddyCloud
  function init() {
    if (!cfg || !window.WorkBuddyCloud || !window.WorkBuddyCloud.createWorkBuddyCloud) {
      toast('云服务组件未能加载，提交暂不可用，请检查网络后刷新页面', 'warning');
      return;
    }
    cloud = window.WorkBuddyCloud.createWorkBuddyCloud({
      endpoint: cfg.endpoint,
      oauthRelayBaseUrl: cfg.oauthRelayBaseUrl,
      publishableKey: cfg.publishableKey
    });
    ready = true;
  }

  // 依据表单字段特征决定写入哪张表（三个表单字段互不重叠，用 name 判定最稳）
  function resolveTarget(form) {
    var q = function (n) { return form.querySelector('[name="' + n + '"]'); };
    if (q('item') && q('mail')) {
      return {
        table: 'service_alerts',
        fields: {
          item: 'item', region: 'region', threshold: 'price', mail: 'mail'
        }
      };
    }
    if (q('note') && q('phone')) {
      return {
        table: 'join_applications',
        fields: {
          company: 'company', role: 'role', category: 'category',
          region: 'region', contact: 'contact', phone: 'phone', note: 'note'
        }
      };
    }
    if (q('topic') && q('message')) {
      return {
        table: 'contact_requests',
        fields: {
          company: 'company', contact: 'contact', topic: 'topic',
          region: 'region', message: 'message'
        }
      };
    }
    return null;
  }

  function collect(form, fieldMap) {
    var row = {};
    Object.keys(fieldMap).forEach(function (col) {
      var el = form.querySelector('[name="' + fieldMap[col] + '"]');
      if (!el) return;
      var v = (el.value || '').trim();
      if (col === 'threshold') {
        var n = parseFloat(v);
        row[col] = isNaN(n) ? null : n;
      } else {
        row[col] = v === '' ? null : v;
      }
    });
    return row;
  }

  function setBusy(form, busy) {
    var btn = form.querySelector('[type="submit"]');
    if (!btn) return;
    if (busy) {
      btn.dataset._orig = btn.textContent;
      btn.textContent = '提交中…';
      btn.disabled = true;
    } else {
      if (btn.dataset._orig) btn.textContent = btn.dataset._orig;
      btn.disabled = false;
    }
  }

  // 捕获阶段：抢在页面冒泡型“演示 toast”之前
  document.addEventListener('submit', function (e) {
    var form = e.target;
    if (!form || form.tagName !== 'FORM') return;
    var target = resolveTarget(form);
    if (!target) return; // 非云接入表单，交回原逻辑

    e.preventDefault();
    e.stopImmediatePropagation(); // 阻止后续演示处理器弹“不会真实发送”

    if (!ready) {
      init();
      if (!ready) return;
    }

    var row = collect(form, target.fields);
    setBusy(form, true);

    // 不链 .select()：这三张表是只写公开表单，未开放 SELECT，
    // insert().select() 会因缺少 RETURNING 所需的 SELECT 权限被 42501 拒绝，
    // 也会让访客读到他人的手机号/邮箱。仅 insert，按 error 判定即可。
    cloud.database.from(target.table).insert(row).then(function (res) {
      setBusy(form, false);
      if (res && res.error) {
        var code = res.error.code;
        if (code === '42501' || String(res.error.message).indexOf('row-level security') >= 0) {
          toast('提交未获授权，请联系平台管理员', 'warning');
        } else if (code === '42P01') {
          toast('云端数据表尚未就绪，请稍后再试', 'warning');
        } else {
          toast('提交失败：' + (res.error.message || '请稍后重试'), 'warning');
        }
        return;
      }
      toast('提交成功，我们已收到您的信息', 'success');
      form.reset();
    }).catch(function (err) {
      setBusy(form, false);
      toast('网络异常，提交未完成：' + (err && err.message ? err.message : '请检查网络后重试'), 'warning');
    });
  }, true);

  // DOMContentLoaded 后初始化（CDN 脚本须先加载完成）
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
