/**
 * Hero Auto-Slide Background Transition Engine
 * Smoothly auto-slides between curated Indian destination photography
 * using GPU-accelerated horizontal slide transitions (GSAP with CSS fallback).
 */

(function (global) {
  "use strict";

  function createRippleTransition(container, options) {
    if (!container) return null;
    const opts = options || {};
    const items = opts.items || [];
    if (items.length === 0) return null;

    const autoPlay = opts.autoPlay !== false;
    const autoPlayInterval = opts.autoPlayInterval || 4000;
    const duration = Math.min(1.2, opts.duration || 0.9);
    const onIndexChange = opts.onIndexChange || null;

    container.innerHTML = "";

    const track = document.createElement("div");
    track.className = "hero-slide-track";
    track.style.cssText =
      "position:relative;width:100%;height:100%;overflow:hidden;background:linear-gradient(135deg,#0E4D54 0%,#0D3349 50%,#081A2D 100%);";
    container.appendChild(track);

    function createSlideEl() {
      const el = document.createElement("div");
      el.className = "hero-slide";
      el.style.cssText =
        "position:absolute;inset:0;width:100%;height:100%;background-size:cover;background-position:center;will-change:transform;";
      return el;
    }

    let activeEl = createSlideEl();
    let incomingEl = createSlideEl();
    incomingEl.style.transform = "translate3d(100%, 0, 0)";
    track.appendChild(activeEl);
    track.appendChild(incomingEl);

    const resolvedUrls = new Array(items.length).fill(null);

    function getRawUrl(idx) {
      const item = items[idx];
      return typeof item === "string" ? item : item && item.image ? item.image : "";
    }

    function preloadImage(idx) {
      const safeIdx = (idx + items.length) % items.length;
      if (resolvedUrls[safeIdx]) return;
      const url = getRawUrl(safeIdx);
      if (!url) return;
      const img = new Image();
      img.crossOrigin = "anonymous";
      img.onload = () => {
        resolvedUrls[safeIdx] = url;
      };
      img.onerror = () => {
        const firstGood = resolvedUrls.find(Boolean);
        if (firstGood) resolvedUrls[safeIdx] = firstGood;
      };
      img.src = url;
    }

    function applySlideBg(el, idx) {
      const safeIdx = (idx + items.length) % items.length;
      const url = resolvedUrls[safeIdx] || getRawUrl(safeIdx);
      if (url) {
        el.style.backgroundImage = `url("${url}")`;
      }
    }

    // Initialize first slide and preload next slides
    applySlideBg(activeEl, 0);
    for (let i = 0; i < Math.min(4, items.length); i++) {
      preloadImage(i);
    }

    let currentIndex = 0;
    let isTransitioning = false;
    let autoPlayTimer = null;

    function transitionTo(targetIdx, direction = 1) {
      if (isTransitioning || items.length <= 1) return;
      const nextIdx = (targetIdx + items.length) % items.length;
      if (nextIdx === currentIndex) return;

      isTransitioning = true;
      preloadImage(nextIdx);
      preloadImage((nextIdx + 1) % items.length);

      const enterFrom = direction >= 0 ? "100%" : "-100%";
      const exitTo = direction >= 0 ? "-100%" : "100%";

      applySlideBg(incomingEl, nextIdx);

      const finish = () => {
        const prev = activeEl;
        activeEl = incomingEl;
        incomingEl = prev;
        incomingEl.style.transition = "none";
        incomingEl.style.transform = "translate3d(100%, 0, 0)";
        currentIndex = nextIdx;
        isTransitioning = false;
        if (onIndexChange) onIndexChange(currentIndex, items[currentIndex]);
      };

      if (global.gsap) {
        global.gsap.set(incomingEl, { x: enterFrom, force3D: true });
        global.gsap.set(activeEl, { x: "0%", force3D: true });
        global.gsap.to(activeEl, {
          x: exitTo,
          duration: duration,
          ease: "power2.inOut",
          force3D: true,
        });
        global.gsap.to(incomingEl, {
          x: "0%",
          duration: duration,
          ease: "power2.inOut",
          force3D: true,
          onComplete: finish,
        });
      } else {
        incomingEl.style.transition = "none";
        incomingEl.style.transform = `translate3d(${enterFrom}, 0, 0)`;
        void incomingEl.offsetWidth;
        const cssTrans = `transform ${duration}s cubic-bezier(0.4, 0, 0.2, 1)`;
        activeEl.style.transition = cssTrans;
        incomingEl.style.transition = cssTrans;
        activeEl.style.transform = `translate3d(${exitTo}, 0, 0)`;
        incomingEl.style.transform = "translate3d(0%, 0, 0)";
        setTimeout(finish, Math.round(duration * 1000) + 20);
      }
    }

    function next() {
      transitionTo(currentIndex + 1, 1);
    }

    function previous() {
      transitionTo(currentIndex - 1, -1);
    }

    function startAutoPlay() {
      if (!autoPlay || autoPlayTimer) return;
      autoPlayTimer = setInterval(() => {
        if (!document.hidden) {
          next();
        }
      }, autoPlayInterval);
    }

    function stopAutoPlay() {
      if (autoPlayTimer) {
        clearInterval(autoPlayTimer);
        autoPlayTimer = null;
      }
    }

    track.addEventListener("click", () => {
      stopAutoPlay();
      next();
      startAutoPlay();
    });

    function destroy() {
      stopAutoPlay();
      if (global.gsap) {
        global.gsap.killTweensOf(activeEl);
        global.gsap.killTweensOf(incomingEl);
      }
      container.innerHTML = "";
    }

    startAutoPlay();
    if (onIndexChange) {
      onIndexChange(0, items[0]);
    }

    return {
      next,
      previous,
      transitionTo,
      startAutoPlay,
      stopAutoPlay,
      destroy,
      getCurrentIndex: () => currentIndex,
    };
  }

  global.createRippleTransition = createRippleTransition;
})(window);
