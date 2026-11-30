// زرار الرجوع (أندرويد) جوه المول: يقفل النافذة المفتوحة، وبعدها يخرج من المول
(function () {
  function wrap() {
    var base = window.waeiBack;
    if (!base || base.mall) return;
    var next = function () {
      var el = document.querySelector('.wa-panel [data-wa-close], .wa-panel [data-hub-close], .wa-panel .wa-x:not([data-mall-close]), .wa-panel .wa-btn.ghost')
        || document.querySelector('[data-mall-close]');
      if (el) { el.click(); return 'handled'; }
      return base();
    };
    next.mall = true;
    window.waeiBack = next;
  }
  wrap();
  window.addEventListener('load', wrap);
})();

// الموبايل: عداد العملات كان بيغطي زراير الحوار، فبيختفي وقت ما ورقة الكلام أو مشهد المقدمة مفتوحين
(function () {
  var st = document.createElement('style');
  st.textContent = 'body:has(.sheet) .wa-eco, body:has([data-skip]) .wa-eco { display: none !important; }';
  document.head.appendChild(st);
})();
