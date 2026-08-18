/* CloudGuard — Atmosphere
 *
 * One reusable module, loaded by all five pages. It builds the fixed layer
 * stack (rain canvas, clouds, radar, glow, lightning), sizes it to the
 * viewport, and drives the rain on a single requestAnimationFrame loop.
 *
 * Intensity is per-page, set with a body attribute:
 *
 *     <body data-atmosphere="strong">    index
 *     <body data-atmosphere="medium">    forecast
 *     <body data-atmosphere="soft">      events
 *     <body data-atmosphere="minimal">   technology, history
 *
 * Rain falls DOWNWARD: every drop advances y by a positive speed each frame
 * and re-enters above the viewport once it passes the bottom edge. Because
 * the stack is position:fixed, the atmosphere does not scroll away with the
 * hero — it stays behind the content from the top of the page to the footer.
 */
window.Atmosphere = (function () {
  'use strict';

  // rain: multiplier on drop density. clouds/radar: layer opacity.
  var PROFILES = {
    strong:  { rain: 1.00, clouds: 1.00, radar: 0.55, lightning: true  },
    medium:  { rain: 0.70, clouds: 0.80, radar: 0.35, lightning: false },
    soft:    { rain: 0.55, clouds: 0.65, radar: 0.22, lightning: false },
    minimal: { rain: 0.35, clouds: 0.50, radar: 0.00, lightning: false }
  };

  // Three depth bands. Distant rain is slow, faint and short; foreground rain
  // is sparse, faster and slightly brighter. Together they give parallax.
  var DEPTHS = [
    { share: 0.55, speed: [1.6, 3.0], len: [6, 13],  alpha: [0.05, 0.13], width: [0.4, 0.7], drift: 0.15 },
    { share: 0.33, speed: [3.4, 6.0], len: [12, 22], alpha: [0.12, 0.24], width: [0.6, 1.0], drift: 0.30 },
    { share: 0.12, speed: [6.5, 10.0], len: [20, 34], alpha: [0.20, 0.34], width: [0.9, 1.5], drift: 0.55 }
  ];

  var motionQuery = window.matchMedia('(prefers-reduced-motion: reduce)');

  var root = null, canvas = null, ctx = null, lightning = null;
  var width = 0, height = 0, dpr = 1;
  var drops = [];
  var frame = null;
  var lightningTimer = null;
  var profile = PROFILES.minimal;
  var started = false;

  function rand(range) {
    return range[0] + Math.random() * (range[1] - range[0]);
  }

  /* Density scales with viewport area, then down again on small screens so
     phones and tablets do far less per-frame work than desktops. */
  function dropCount() {
    var w = window.innerWidth;
    var tier = w >= 1280 ? 1.0 : w >= 768 ? 0.55 : 0.3;
    var byArea = (width * height) / 4200;
    return Math.max(24, Math.min(520, Math.round(byArea * tier * profile.rain)));
  }

  function build() {
    root = document.createElement('div');
    root.id = 'cloudguard-atmosphere';
    root.setAttribute('aria-hidden', 'true');

    canvas = document.createElement('canvas');
    canvas.id = 'rain-canvas';
    root.appendChild(canvas);

    ['cloud-layer', 'radar-layer', 'atmospheric-glow', 'lightning-layer'].forEach(function (cls) {
      var el = document.createElement('div');
      el.className = cls;
      root.appendChild(el);
      if (cls === 'lightning-layer') lightning = el;
    });

    ctx = canvas.getContext('2d');
    document.body.prepend(root);
  }

  function applyProfile() {
    var name = document.body.getAttribute('data-atmosphere') || 'minimal';
    profile = PROFILES[name] || PROFILES.minimal;
    root.style.setProperty('--atmos-cloud-opacity', String(profile.clouds));
    root.style.setProperty('--atmos-radar-opacity', String(profile.radar));
  }

  function resize() {
    width = window.innerWidth;
    height = window.innerHeight;
    // Cap the backing store so 3x displays don't triple the fill cost.
    dpr = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = Math.round(width * dpr);
    canvas.height = Math.round(height * dpr);
    canvas.style.width = width + 'px';
    canvas.style.height = height + 'px';
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  }

  function seed() {
    drops = [];
    var total = dropCount();
    DEPTHS.forEach(function (depth) {
      var n = Math.round(total * depth.share);
      for (var i = 0; i < n; i++) {
        drops.push({
          x: Math.random() * width,
          y: Math.random() * height,
          len: rand(depth.len),
          speed: rand(depth.speed),
          alpha: rand(depth.alpha),
          width: rand(depth.width),
          drift: depth.drift
        });
      }
    });
  }

  function paint(advance) {
    ctx.clearRect(0, 0, width, height);
    for (var i = 0; i < drops.length; i++) {
      var d = drops[i];
      ctx.beginPath();
      ctx.moveTo(d.x, d.y);
      // Streak trails behind the drop, i.e. upward from its leading edge.
      ctx.lineTo(d.x + d.drift, d.y - d.len);
      ctx.strokeStyle = 'rgba(164, 214, 255, ' + d.alpha + ')';
      ctx.lineWidth = d.width;
      ctx.stroke();

      if (!advance) continue;

      d.y += d.speed;      // DOWNWARD. Never negative.
      d.x -= d.drift;      // slight wind shear
      if (d.y - d.len > height) {
        d.y = -Math.random() * 40;
        d.x = Math.random() * width;
      }
      if (d.x < -20) d.x = width + 20;
    }
  }

  function tick() {
    paint(true);
    frame = window.requestAnimationFrame(tick);
  }

  function start() {
    if (frame !== null || motionQuery.matches || document.hidden) return;
    frame = window.requestAnimationFrame(tick);
  }

  function stop() {
    if (frame !== null) window.cancelAnimationFrame(frame);
    frame = null;
  }

  function scheduleLightning() {
    if (lightningTimer) window.clearTimeout(lightningTimer);
    if (!profile.lightning || motionQuery.matches) return;
    // Rare by design: one brief flicker every 35-80 seconds.
    lightningTimer = window.setTimeout(function () {
      if (!document.hidden && lightning) {
        lightning.classList.remove('flash');
        void lightning.offsetWidth;   // restart the animation
        lightning.classList.add('flash');
      }
      scheduleLightning();
    }, 35000 + Math.random() * 45000);
  }

  function apply() {
    applyProfile();
    resize();
    seed();
    if (motionQuery.matches) {
      // Reduced motion: keep the atmosphere, remove the movement. One still
      // frame of rain is drawn and never advanced.
      stop();
      if (lightningTimer) window.clearTimeout(lightningTimer);
      paint(false);
      return;
    }
    start();
    scheduleLightning();
  }

  var resizeTimer = null;
  function onResize() {
    if (resizeTimer) window.clearTimeout(resizeTimer);
    resizeTimer = window.setTimeout(apply, 150);
  }

  function init() {
    if (started) return;
    started = true;
    build();
    apply();
    window.addEventListener('resize', onResize);
    document.addEventListener('visibilitychange', function () {
      if (document.hidden) stop();
      else if (!motionQuery.matches) start();
    });
    motionQuery.addEventListener('change', apply);
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }

  return {
    init: init,
    // Exposed for tests and debugging.
    get dropCount() { return drops.length; },
    get profile() { return profile; },
    isAnimating: function () { return frame !== null; }
  };
})();
