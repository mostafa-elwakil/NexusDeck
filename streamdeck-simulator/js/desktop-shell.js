/**
 * NexusDeck desktop-shell bridge.
 *
 * The same UI runs in a browser (https://nexusdeck/ or localhost:8765) and
 * inside the native desktop window (pywebview / WebView2). In the desktop
 * window external links, OAuth logins and download links must open in the
 * user's normal browser instead of navigating the app window away from the
 * local Studio UI.
 */
(function () {
    'use strict';

    function desktopApi() {
        return (window.pywebview && window.pywebview.api) || null;
    }

    function isExternalUrl(url) {
        if (!url) return false;
        try {
            const parsed = new URL(url, window.location.href);
            if (parsed.protocol === 'mailto:' || parsed.protocol === 'tel:') {
                return true;
            }
            if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') {
                return false;
            }
            return parsed.origin !== window.location.origin;
        } catch (error) {
            return /^(https?:|mailto:|tel:)/i.test(String(url));
        }
    }

    function openExternal(url) {
        const api = desktopApi();
        if (!api || typeof api.open_external !== 'function') return false;
        try {
            api.open_external(String(url));
            return true;
        } catch (error) {
            return false;
        }
    }

    // window.open(): OAuth, update downloads, default-browser URL actions.
    const nativeOpen = window.open ? window.open.bind(window) : null;
    window.open = function (url, target, features) {
        const api = desktopApi();
        if (api && url && isExternalUrl(String(url))) {
            openExternal(url);
            return null;
        }
        // Allow same-origin internal windows (if any) through the native call.
        if (nativeOpen) return nativeOpen(url, target, features);
        return null;
    };

    // Anchor clicks: external links and file downloads go to the real browser.
    document.addEventListener('click', function (event) {
        if (!desktopApi()) return;
        if (event.defaultPrevented || event.button !== 0) return;
        const link = event.target && event.target.closest
            ? event.target.closest('a[href]')
            : null;
        if (!link) return;
        const href = link.getAttribute('href') || '';
        if (!href || href.startsWith('#') || href.toLowerCase().startsWith('javascript:')) {
            return;
        }
        const hrefAttr = (link.getAttribute('href') || '').trim();
        if (/^(blob:|data:)/i.test(hrefAttr)) return; // in-app file export
        const download = link.hasAttribute('download');
        const newTab = (link.getAttribute('target') || '').toLowerCase() === '_blank';
        if (download || newTab || isExternalUrl(link.href)) {
            if (openExternal(link.href)) {
                event.preventDefault();
                event.stopPropagation();
            }
        }
    }, true);

    // Mark the document so CSS can opt into desktop-specific tweaks later.
    function markDesktop() {
        if (desktopApi()) {
            document.documentElement.classList.add('desktop-shell');
        }
    }
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', markDesktop);
    } else {
        markDesktop();
    }
    // pywebview injects window.pywebview asynchronously; re-check once ready.
    window.addEventListener('pywebviewready', markDesktop);
})();
