// ==UserScript==
// @name         Torn Market Intelligence - copy visible auction ID
// @version      0.2.0
// @match        https://www.torn.com/amarket.php*
// @match        https://torn.com/amarket.php*
// @grant        GM_setClipboard
// @noframes
// ==/UserScript==
(() => {
    'use strict';
    const button = document.createElement('button');
    button.type = 'button';
    button.textContent = 'Copy auction ID';
    button.title = 'Paste into Market Intelligence → Find & watch → Auction. Preview before reporting a bid.';
    button.style.cssText = 'position:fixed;bottom:5rem;right:1rem;z-index:9999;padding:.65rem;border-radius:.5rem;background:#143349;color:white';
    let selected = '';
    document.addEventListener('selectionchange', () => {
        const text = window.getSelection()?.toString().trim() || '';
        if (text) selected = text.slice(0, 200);
    });
    button.addEventListener('click', async event => {
        if (!event.isTrusted || document.hidden || !document.hasFocus()) return;
        const match = /^auction\s*(?:id|number|#)\s*[:#]?\s*([1-9]\d{0,17})$/i.exec(selected);
        const current = selected;
        selected = '';
        if (!match || !document.body.innerText.includes(current)) {
            alert('Select the complete visible label, for example Auction ID: 123456. If absent, use /findauction by seller instead.');
            return;
        }
        const id = match[1];
        try {
            if (typeof GM_setClipboard === 'function') await GM_setClipboard(id);
            else await navigator.clipboard.writeText(id);
            button.textContent = 'Copied #' + id;
            setTimeout(() => { button.textContent = 'Copy auction ID'; }, 2000);
        } catch {
            prompt('Copy this auction ID', id);
        }
    });
    document.body.append(button);
})();
