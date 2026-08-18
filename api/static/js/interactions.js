/* CloudGuard — Shared interaction layer
 *
 * Loaded on all five pages. Three independent, small responsibilities:
 *   1. Navbar: adds .navbar-scrolled once the page scrolls past the hero.
 *   2. Reveal: fades/slides .reveal elements in as they enter the viewport.
 *   3. Cursor: a desktop-only glow dot that follows the pointer and expands
 *      over interactive/data elements. Never replaces the system cursor.
 *
 * All three respect prefers-reduced-motion and stay out of the way on touch
 * devices. Nothing here touches z-index 0-10 (atmosphere/content) or intercepts
 * pointer events on real UI.
 */
(function () {
  'use strict';

  var motionQuery = window.matchMedia('(prefers-reduced-motion: reduce)');
  var coarseQuery = window.matchMedia('(pointer: coarse)');

  /* --- 1. Navbar scroll state -------------------------------------------- */
  var nav = document.querySelector('.navbar');
  if (nav) {
    var onScroll = function () {
      nav.classList.toggle('navbar-scrolled', window.scrollY > 24);
    };
    onScroll();
    window.addEventListener('scroll', onScroll, { passive: true });
  }

  /* --- 2. Scroll reveal ---------------------------------------------------- */
  var revealEls = document.querySelectorAll('.reveal');
  if (revealEls.length) {
    if (motionQuery.matches || !('IntersectionObserver' in window)) {
      revealEls.forEach(function (el) { el.classList.add('is-visible'); });
    } else {
      var io = new IntersectionObserver(function (entries) {
        entries.forEach(function (entry) {
          if (entry.isIntersecting) {
            entry.target.classList.add('is-visible');
            io.unobserve(entry.target);
          }
        });
      }, { threshold: 0.15, rootMargin: '0px 0px -8% 0px' });
      revealEls.forEach(function (el, i) {
        el.style.setProperty('--reveal-i', i % 6);
        io.observe(el);
      });
    }
  }

  /* --- 3. Custom cursor ---------------------------------------------------- */
  if (!motionQuery.matches && !coarseQuery.matches && matchMedia('(hover: hover)').matches) {
    var dot = document.createElement('div');
    dot.id = 'cg-cursor';
    dot.setAttribute('aria-hidden', 'true');
    document.body.appendChild(dot);

    var x = 0, y = 0, raf = null;
    function move() {
      dot.style.transform = 'translate3d(' + x + 'px,' + y + 'px,0)';
      raf = null;
    }
    window.addEventListener('mousemove', function (e) {
      x = e.clientX; y = e.clientY;
      if (raf === null) raf = requestAnimationFrame(move);
    }, { passive: true });

    document.addEventListener('mouseover', function (e) {
      var t = e.target.closest && e.target.closest('a, button, .card, .feature-card, .usecase-card, [data-cursor-glow]');
      dot.classList.toggle('cg-cursor-hover', !!t);
    }, { passive: true });

    document.addEventListener('mouseleave', function () {
      dot.style.opacity = '0';
    });
    document.addEventListener('mouseenter', function () {
      dot.style.opacity = '1';
    });
  }
})();
