/**
 * NexusDeck Studio UI Editor
 * Visual editor for customizing buttons, creating actions, and managing profiles
 */

const StudioGridSpansLib = (typeof GridSpans !== 'undefined')
    ? GridSpans
    : (typeof require === 'function' ? require('./grid-spans.js') : null);

class StudioUI {
    constructor(deckCore, actionsEngine, profilesManager, liveKeysManager) {
        this.deck = deckCore;
        this.actions = actionsEngine;
        this.profiles = profilesManager;
        this.liveKeys = liveKeysManager;
        this.selectedButton = null;
        this.editorMode = 'player'; // 'player' or 'studio'
        this.theme = localStorage.getItem('streamdeck_theme') || 'dark';
        this.deviceStatusTimer = null;
        this.transportTimer = null;
        this.transportInfo = null;
        this.esp32Connected = false;
        this.espSettings = null;
        this.obsHandlers = { operationChange: null, testClick: null };
        this.latestUpdate = null;
        this.updateInfoLoaded = false;
        this.audioTimer = null;
        this.audioSliderDragging = false;
        this.audioDragTimer = null;
        this.audioState = null;
        this.audioDeviceSignature = '';
        this.audioOutputSaving = false;
        this.audioActionOutputs = [];
        this.audioPostSeq = 0;
        this.audioAppliedSeq = 0;

        this.iconPresets = [
            { i: '💻', n: 'pc' },
            { i: '⚡', n: 'cmd' },
            { i: '🐳', n: 'docker' },
            { i: '🐙', n: 'github' },
            { i: '🌐', n: 'web' },
            { i: '📡', n: 'ping' },
            { i: '🎥', n: 'obs' },
            { i: '🎮', n: 'game' },
            { i: '💬', n: 'chat' },
            { i: '🖥️', n: 'desk' },
            { i: '📷', n: 'cam' },
            { i: '⏺️', n: 'rec' },
            { i: '⏹️', n: 'stop' },
            { i: '⏯️', n: 'toggle' },
            { i: '▶', n: 'play' },
            { i: '⏱️', n: 'stopwatch' },
            { i: '⏲️', n: 'timer' },
            { i: '🕐', n: 'clock' },
            { i: '🔥', n: 'cpu' },
            { i: '💾', n: 'ram' },
            { i: '🗑️', n: 'clear' },
            { i: '📋', n: 'list' },
            { i: '📝', n: 'note' },
            { i: '📧', n: 'mail' },
            { i: '📅', n: 'cal' },
            { i: '🎵', n: 'music' },
            { i: '📺', n: 'tv' },
            { i: '📸', n: 'snap' },
            { i: '🔢', n: 'num' },
            { i: '⚙️', n: 'settings' },
            { i: '🎬', n: 'scene' },
            { i: '🎞', n: 'film' },
            { i: '🎧', n: 'audio' },
            { i: '🎤', n: 'mic' },
            { i: '🔊', n: 'vol' },
            { i: '🔇', n: 'mute' },
            { i: '⏩', n: 'fwd' },
            { i: '⏪', n: 'rew' },
            { i: '🔀', n: 'shuffle' },
            { i: '🔁', n: 'loop' },
            { i: '📻', n: 'radio' },
            { i: '⏭', n: 'next' },
            { i: '⏮', n: 'prev' },
            { i: '⏏', n: 'eject' },
            { i: '📂', n: 'app' },
            { i: '📁', n: 'dir' },
            { i: '🔍', n: 'find' },
            { i: '✂', n: 'cut' },
            { i: '📌', n: 'pin' },
            { i: '🖨', n: 'print' },
            { i: '🎯', n: 'target' },
            { i: '❤', n: 'fav' },
            { i: '⭐', n: 'star' },
            { i: '✅', n: 'done' },
            { i: '❌', n: 'no' },
            { i: '➕', n: 'add' },
            { i: '➖', n: 'sub' },
            { i: '✏', n: 'edit' },
            { i: '❓', n: 'help' },
            { i: '❗', n: 'alert' },
            { i: '🔔', n: 'bell' },
            { i: '🔕', n: 'quiet' },
            { i: '📞', n: 'call' },
            { i: '📹', n: 'meet' },
            { i: '🤖', n: 'bot' },
            { i: '🦊', n: 'fox' },
            { i: '✈', n: 'send' },
            { i: '📩', n: 'inbox' },
            { i: '🏠', n: 'home' },
            { i: '💡', n: 'light' },
            { i: '🔌', n: 'plug' },
            { i: '🌡', n: 'temp' },
            { i: '🚪', n: 'door' },
            { i: '🔒', n: 'lock' },
            { i: '🔓', n: 'open' },
            { i: '🌀', n: 'fan' },
            { i: '☀', n: 'sun' },
            { i: '🌙', n: 'night' },
            { i: '⏰', n: 'alarm' },
            { i: '🛋', n: 'sofa' },
            { i: '🔋', n: 'batt' },
            { i: '📶', n: 'wifi' },
            { i: '🌤', n: 'weather' },
            { i: '🌧', n: 'rain' },
            { i: '❄', n: 'snow' },
            { i: '💤', n: 'sleep' },
            { i: '☕', n: 'coffee' },
            { i: '🐛', n: 'bug' },
            { i: '🔧', n: 'tool' },
            { i: '📦', n: 'box' },
            { i: '🚀', n: 'deploy' },
            { i: '⌨', n: 'keys' },
            { i: '🎹', n: 'piano' },
            { i: '🧠', n: 'brain' },
            { i: '🧪', n: 'test' },
            { i: '🏷', n: 'tag' },
            { i: '🔗', n: 'link' },
            { i: '📎', n: 'attach' },
            { i: '🧹', n: 'clean' },
            { i: '📈', n: 'trend' },
            { i: '📉', n: 'drop' },
            { i: '🔐', n: 'sec' },
            { i: '📖', n: 'read' },
            { i: '🚗', n: 'car' },
            { i: '🛒', n: 'cart' },
            { i: '💰', n: 'cash' },
            { i: '🕹', n: 'joy' },
            { i: '🎲', n: 'dice' },
            { i: '🔴', n: 'live' },
            { i: '🟢', n: 'on' },
            { i: '⏸', n: 'pause' }
        ];

        this.presetFiles = [
            { file: 'obs_profile.json', label: 'OBS Studio' },
            { file: 'devops_profile.json', label: 'DevOps' },
            { file: 'media_profile.json', label: 'Media' },
            { file: 'productivity_profile.json', label: 'Productivity' }
        ];

        this.init();
    }

    init() {
        this.createStudioUI();
        this.applyTheme(this.theme);
        this.attachLightPanel();
        this.attachEventListeners();
        this.checkForUpdates(false);
        this.loadCompanionVersion();
        setInterval(() => this.checkForUpdates(false), 6 * 3600 * 1000);
        this.refreshProfileSwitcher();
        this.updateServerStatus(this.actions.serverAvailable);
    }

    // Show the running companion version in the footer: the only reliable way
    // to tell whether the installed build actually carries a given feature
    // (the v2.4.9 installer accidentally shipped the 2.4.4 companion).
    async loadCompanionVersion() {
        try {
            const response = await fetch(`${this.actions.serverUrl}/api/health`);
            if (!response.ok) return;
            const data = await response.json();
            const chip = document.getElementById('companion-version');
            if (chip && data.version) {
                chip.textContent = `v${data.version}`;
                chip.title = `${data.server || 'NexusDeck Companion'} v${data.version} (${data.platform || ''})`;
            }
            const currentVersion = document.getElementById('update-current-version');
            if (currentVersion && data.version) currentVersion.textContent = `v${data.version}`;
        } catch (error) {
            // server offline: keep the placeholder
        }
    }

    // Fill the view-mode profile dropdown from the server (home slots first,
    // falling back to every stored profile). Hidden entirely while offline
    // or when fewer than two profiles exist.
    async refreshProfileSwitcher() {
        const select = document.getElementById('view-profile-select');
        if (!select || !this.actions.serverUrl) return;
        const escape = (s) => String(s)
            .replace(/&/g, '&amp;').replace(/</g, '&lt;')
            .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
        try {
            const response = await fetch(`${this.actions.serverUrl}/api/profiles`);
            if (!response.ok) return;
            const data = await response.json();
            let names = (data.slots || []).map((n) => String(n)).filter(Boolean);
            if (names.length < 2) {
                names = (data.profiles || []).map((n) => String(n)).filter(Boolean);
            }
            if (names.length < 2) return;
            const current = String(data.current || '');
            if (names.length && !names.includes(current)) names = [current, ...names];
            select.innerHTML = names
                .map((name) => `<option value="${escape(name)}"${name === current ? ' selected' : ''}>${escape(name)}</option>`)
                .join('');
            select.style.display = '';
        } catch (error) {
            console.warn('Profile switcher unavailable:', error);
        }
    }

    createStudioUI() {
        const header = this.createToolbar();
        document.body.prepend(header);

        const footer = document.createElement('footer');
        footer.className = 'app-footer';
        footer.innerHTML = `
            <p class="footer-hint"><kbd>Ctrl</kbd>+<kbd>E</kbd> studio · <kbd>Ctrl</kbd>+<kbd>S</kbd> save · click a key to run</p>
            <div class="footer-status-group">
                <span id="companion-version" class="status-pill" title="Companion server version">v—</span>
                <div id="connection-status" class="status-pill connection-pill is-offline" role="status" title="How the deck is connected">
                    <span class="connection-icon" aria-hidden="true"></span><span class="connection-label">Link —</span>
                </div>
                <div id="esp32-status" class="status-pill is-offline" role="status" title="ESP32 hardware sync">ESP32 offline</div>
                <div id="server-status" class="status-pill is-offline" role="status">Companion offline</div>
            </div>
        `;
        document.body.appendChild(footer);

        const studioContainer = document.createElement('div');
        studioContainer.id = 'studio-container';
        studioContainer.className = 'studio-hidden';
        studioContainer.appendChild(this.createInspector());
        studioContainer.appendChild(this.createProfilesPanel());
        studioContainer.appendChild(this.createHistoryPanel());
        document.body.appendChild(studioContainer);
        document.body.appendChild(this.createSettingsModal());
        document.body.appendChild(this.createLightPanel());
    }

    createToolbar() {
        const toolbar = document.createElement('header');
        toolbar.className = 'studio-toolbar app-header';
        toolbar.innerHTML = `
            <div class="toolbar-section brand-section">
                <div class="app-brand">
                    <span class="brand-mark">OD</span>
                    <div class="brand-copy">
                        <strong>NexusDeck</strong>
                        <span>Studio</span>
                    </div>
                </div>
            </div>
            <div class="toolbar-section">
                <button id="btn-toggle-mode" class="toolbar-btn" title="Toggle Studio Mode">
                    <span class="icon">✎</span>
                    <span class="label">Studio</span>
                </button>
                <button id="btn-save-profile" class="toolbar-btn" title="Save Current Profile">
                    <span class="icon">▾</span>
                    <span class="label">Save</span>
                </button>
                <button id="btn-clear-deck" class="toolbar-btn" title="Clear All Buttons">
                    <span class="icon">✕</span>
                    <span class="label">Clear</span>
                </button>
                <select id="view-profile-select" class="toolbar-btn" title="Switch active profile without opening Studio" style="display: none;"></select>
                <button id="btn-toggle-history" class="toolbar-btn" title="Show/hide activity">
                    <span class="icon">≡</span>
                    <span class="label">Activity</span>
                    <span class="badge" id="history-badge" style="display: none;">0</span>
                </button>
                <button id="btn-toggle-theme" class="toolbar-btn" title="Switch to light mode" aria-label="Switch to light mode">
                    <span class="icon">☀</span>
                    <span class="label">Day</span>
                </button>
                <button id="btn-toggle-light" class="toolbar-btn" title="ESP32 LED light panel (whole-strip control)" aria-label="LED light panel">
                    <span class="icon">💡</span>
                    <span class="label">Light</span>
                </button>
                <button id="btn-update-banner" class="toolbar-btn" title="A newer NexusDeck release is available" style="display: none; color: #ffcc33;">
                    <span class="icon">⬆</span>
                    <span class="label" id="update-banner-label">Update</span>
                </button>
            </div>
            <div class="toolbar-section">
                <label>Size</label>
                <span class="toolbar-select">4×3</span>
            </div>
            <div class="toolbar-section">
                <button id="btn-export-profile" class="toolbar-btn" title="Export Profile">
                    <span class="label">Export</span>
                </button>
                <button id="btn-import-profile" class="toolbar-btn" title="Import Profile">
                    <span class="label">Import</span>
                </button>
                <input type="file" id="file-import-profile" accept=".json" style="display: none;">
            </div>
            <div class="toolbar-section toolbar-settings-section">
                <button id="btn-settings" class="toolbar-btn toolbar-btn-settings" title="Settings" aria-label="Settings" aria-haspopup="dialog" aria-expanded="false">
                    <span class="icon">⚙</span>
                    <span class="label">Settings</span>
                </button>
            </div>
        `;
        return toolbar;
    }

    createInspector() {
        const inspector = document.createElement('div');
        inspector.id = 'inspector-panel';
        inspector.className = 'inspector-panel';
        inspector.innerHTML = `
            <div class="inspector-header">
                <div>
                    <p class="panel-kicker">Key editor</p>
                    <h3>Inspector</h3>
                </div>
                <button id="btn-close-inspector" class="close-btn">×</button>
            </div>
            <div class="inspector-content">
                <div class="inspector-empty">
                    <p>Select a key on the deck to edit its label, color, and action.</p>
                </div>
                <div class="inspector-editor" style="display: none;">
                    <div class="form-group">
                        <label>Label</label>
                        <input type="text" id="input-label" class="form-control" placeholder="Button Label">
                    </div>

                    <div class="form-group">
                        <label>Icon (Emoji or text for CYD)</label>
                        <input type="text" id="input-icon" class="form-control" placeholder="🎯 or OBS">
                        <div id="icon-picker" class="icon-picker" role="listbox" aria-label="Icon presets"></div>
                    </div>

                    <div id="button-preview" class="button-preview" aria-label="Key preview">
                        <div class="button-preview-face">
                            <span class="button-preview-icon"></span>
                            <span class="button-preview-label"></span>
                        </div>
                        <p class="button-preview-note"></p>
                    </div>

                    <div class="form-group">
                        <label>Background Color</label>
                        <div class="color-picker-group">
                            <input type="color" id="input-color" class="color-input" value="#1a1a2e">
                            <input type="text" id="input-color-text" class="form-control color-text" value="#1a1a2e">
                        </div>
                        <div class="color-presets">
                            <button class="color-preset" data-color="#1a1a2e" style="background: #1a1a2e"></button>
                            <button class="color-preset" data-color="#007acc" style="background: #007acc"></button>
                            <button class="color-preset" data-color="#2496ed" style="background: #2496ed"></button>
                            <button class="color-preset" data-color="#1db954" style="background: #1db954"></button>
                            <button class="color-preset" data-color="#ff0000" style="background: #ff0000"></button>
                            <button class="color-preset" data-color="#ea4335" style="background: #ea4335"></button>
                            <button class="color-preset" data-color="#4285f4" style="background: #4285f4"></button>
                            <button class="color-preset" data-color="#217346" style="background: #217346"></button>
                        </div>
                    </div>

                    <div class="form-group">
                        <label>Button size (merge grid cells)</label>
                        <div style="display: flex; gap: 8px; align-items: center;">
                            <label for="input-col-span" style="flex: none; margin: 0; font-size: 12px;">Width</label>
                            <select id="input-col-span" class="form-control" style="flex: 1;"></select>
                            <label for="input-row-span" style="flex: none; margin: 0; font-size: 12px;">Height</label>
                            <select id="input-row-span" class="form-control" style="flex: 1;"></select>
                        </div>
                        <div style="display: flex; gap: 8px; align-items: center; margin-top: 6px;">
                            <small id="span-hint" style="flex: 1; opacity: 0.75; line-height: 1.35;"></small>
                            <button type="button" id="btn-split-button" class="btn btn-secondary" style="flex: none; padding: 5px 9px; font-size: 12px;">Split 1×1</button>
                        </div>
                        <small style="display: block; margin-top: 4px; opacity: 0.65;">Wider/taller buttons merge adjacent cells into one large key. Merging clears covered cells after confirmation.</small>
                    </div>

                    <div class="form-group">
                        <label>Action Type</label>
                        <select id="select-action-type" class="form-control">
                            <option value="">No Action</option>
                            <option value="open_url">Open URL</option>
                            <option value="open_app">Open Application</option>
                            <option value="run_command">Run Command</option>
                            <option value="keyboard_shortcut">Keyboard Shortcut</option>
                            <option value="audio_volume">Audio Volume</option>
                            <option value="audio_output">Audio Output Device</option>
                            <option value="home_assistant">Home Assistant</option>
                            <option value="obs_control">OBS Control</option>
                            <option value="copy_text">Copy Text</option>
                            <option value="http_check">HTTP Health Check</option>
                            <option value="ping">Ping Host</option>
                            <option value="docker_command">Docker Command</option>
                            <option value="switch_profile">Switch Profile (Cycle)</option>
                            <option value="calendar">Calendar (Google)</option>
                            <option value="spotify">Spotify Control</option>
                            <option value="music">Music (SD MP3)</option>
                            <option value="ws2812">WS2812 LED Matrix</option>
                            <option value="macro">Macro (multi-step)</option>
                            <option value="widget">Live Widget</option>
                        </select>
                    </div>

                    <div id="action-config" class="action-config">
                        <!-- Dynamic action configuration will be inserted here -->
                    </div>

                    <div class="form-actions">
                        <button id="btn-apply-changes" class="btn btn-primary">Apply Changes</button>
                        <button id="btn-autofill" class="btn btn-secondary" title="Fill name & icon from the action">✨ Auto-fill</button>
                        <button id="btn-test-action" class="btn btn-secondary">Test Action</button>
                    </div>
                </div>
            </div>
        `;
        return inspector;
    }

    createProfilesPanel() {
        const panel = document.createElement('div');
        panel.id = 'profiles-panel';
        panel.className = 'profiles-panel';
        panel.innerHTML = `
            <div class="panel-header">
                <p class="panel-kicker">Layouts</p>
                <h3>Profiles</h3>
            </div>
            <div class="panel-content">
                <div id="profiles-list" class="profiles-list">
                    <!-- Profiles will be populated here -->
                </div>
                <div class="panel-actions">
                    <button id="btn-new-profile" class="btn btn-block">+ New Profile</button>
                </div>
                <div class="preset-section" id="profile-bg-section">
                    <p class="panel-kicker">ESP32 background</p>
                    <div class="form-group">
                        <label>Profile background color</label>
                        <div class="color-picker-group">
                            <input type="color" id="profile-bg-color" class="color-input" value="#1a1a2e">
                            <input type="text" id="profile-bg-color-text" class="form-control color-text" value="#1a1a2e">
                        </div>
                    </div>
                    <p class="text-muted" style="font-size: 12px; color: #888;">Applies to the whole screen on the next sync.</p>
                    <div class="form-group">
                        <label><input type="checkbox" id="profile-render-pages"> Rich rendered pages (server draws JPEG like OpenDeck)</label>
                    </div>
                </div>
                <div class="preset-section" id="home-page-section">
                    <p class="panel-kicker">ESP32 home page</p>
                    <div class="form-group">
                        <label>City</label>
                        <input type="text" id="home-city" class="form-control" placeholder="Cairo">
                    </div>
                    <div class="form-group">
                        <label>Country</label>
                        <input type="text" id="home-country" class="form-control" placeholder="Egypt">
                    </div>
                    <div class="form-group">
                        <label>Prayer method</label>
                        <select id="home-prayer-method" class="form-control">
                            <option value="5">Egypt (General Authority)</option>
                            <option value="4">Makkah (Umm al-Qura)</option>
                            <option value="3">Muslim World League</option>
                            <option value="2">ISNA North America</option>
                            <option value="1">Karachi</option>
                            <option value="0">Jafari / Shia</option>
                            <option value="7">Tehran</option>
                            <option value="8">Gulf Region</option>
                            <option value="9">Kuwait</option>
                            <option value="10">Qatar</option>
                            <option value="11">Singapore</option>
                            <option value="12">France (UOIF)</option>
                            <option value="13">Turkey (Diyanet)</option>
                            <option value="14">Russia</option>
                            <option value="15">Moonsighting</option>
                        </select>
                    </div>
                    <div class="form-group">
                        <label>Coordinates (optional, skip geocoding)</label>
                        <div style="display: flex; gap: 6px;">
                            <input type="text" id="home-lat" class="form-control" placeholder="Lat">
                            <input type="text" id="home-lon" class="form-control" placeholder="Lon">
                        </div>
                    </div>

                    <div class="form-group">
                        <label>Screen brightness (<span id="home-brightness-val">100</span>%)</label>
                        <input type="range" id="home-brightness" class="form-control" min="10" max="100" value="100">
                    </div>
                    <div class="form-group">
                        <label>Home profile buttons (slot order on ESP32)</label>
                        <select id="home-slot-0" class="form-control home-slot" style="margin-bottom: 6px;"></select>
                        <select id="home-slot-1" class="form-control home-slot" style="margin-bottom: 6px;"></select>
                        <select id="home-slot-2" class="form-control home-slot" style="margin-bottom: 6px;"></select>
                        <select id="home-slot-3" class="form-control home-slot"></select>
                    </div>
                    <div class="panel-actions">
                        <button id="btn-save-home" class="btn btn-block">Save home settings</button>
                    </div>
                    <div id="home-preview" class="history-empty" style="margin-top: 6px;">Home preview: —</div>
                </div>
            </div>
        `;
        return panel;
    }

    createSettingsModal() {
        const modal = document.createElement('div');
        modal.id = 'settings-modal';
        modal.className = 'settings-modal';
        modal.setAttribute('role', 'dialog');
        modal.setAttribute('aria-modal', 'true');
        modal.setAttribute('aria-labelledby', 'settings-title');
        modal.innerHTML = `
            <div class="settings-backdrop" data-close-settings></div>
            <div class="settings-dialog">
                <header class="settings-header">
                    <div>
                        <p class="panel-kicker">NexusDeck preferences</p>
                        <h2 id="settings-title">Settings</h2>
                    </div>
                    <button id="btn-close-settings" class="close-btn" title="Close settings" aria-label="Close settings">×</button>
                </header>
                <div class="settings-body">
                    <nav class="settings-nav" role="tablist" aria-label="Settings sections">
                        <button class="settings-tab is-active" type="button" role="tab" aria-selected="true" data-settings-tab="general">
                            <span class="settings-tab-icon">⚙</span><span>General</span>
                        </button>
                        <button class="settings-tab" type="button" role="tab" aria-selected="false" data-settings-tab="audio">
                            <span class="settings-tab-icon">🔊</span><span>Audio</span>
                        </button>
                        <button class="settings-tab" type="button" role="tab" aria-selected="false" data-settings-tab="deck">
                            <span class="settings-tab-icon">🎛</span><span>Deck</span>
                        </button>
                        <button class="settings-tab" type="button" role="tab" aria-selected="false" data-settings-tab="integrations">
                            <span class="settings-tab-icon">🔗</span><span>Integrations</span>
                        </button>
                        <button class="settings-tab" type="button" role="tab" aria-selected="false" data-settings-tab="security">
                            <span class="settings-tab-icon">🔒</span><span>Security &amp; data</span>
                        </button>
                    </nav>
                    <div class="settings-content">
                        <section class="settings-section is-active" data-settings-panel="general" id="settings-panel-general" role="tabpanel">
                            <div class="settings-section-head">
                                <h3>General</h3>
                                <p>Startup, background behaviour and updates.</p>
                            </div>
                            <div class="system-row">
                                <div>
                                    <div class="system-label">Run in background</div>
                                    <div class="system-hint" id="system-autostart-via">Start automatically at login</div>
                                </div>
                                <label class="switch" title="Toggle background startup">
                                    <input type="checkbox" id="system-autostart-toggle">
                                    <span class="slider"></span>
                                </label>
                            </div>
                            <div class="system-row">
                                <div>
                                    <div class="system-label">Companion server</div>
                                    <div class="system-hint">Stop the background server process</div>
                                </div>
                                <button id="btn-quit-server" class="btn btn-secondary" type="button" style="flex: none;">Quit</button>
                            </div>
                            <div class="system-row" style="display: block;">
                                <div class="system-label">⬆️ Updates</div>
                                <div class="system-hint" id="update-status-line">Checking GitHub for updates…</div>
                                <div class="system-hint" id="update-detail-line"></div>
                                <div style="display: flex; gap: 6px; margin-top: 8px; flex-wrap: wrap;">
                                    <button id="btn-check-update" class="btn btn-secondary" type="button" style="flex: 1; min-width: 110px;">Check now</button>
                                    <button id="btn-download-update" class="btn btn-primary" type="button" style="flex: 1; min-width: 110px; display: none;">Download update</button>
                                </div>
                                <div class="system-hint" style="margin-top: 6px;">
                                    Checks GitHub Releases automatically on startup and every 6 hours. Current version: <strong id="update-current-version">…</strong>
                                </div>
                            </div>
                            <div class="system-status" id="system-status-line"></div>
                        </section>

                        <section class="settings-section" data-settings-panel="audio" id="settings-panel-audio" role="tabpanel">
                            <div class="settings-section-head">
                                <h3>Audio</h3>
                                <p>Companion PC master volume, mute and output device.</p>
                            </div>
                            <div class="system-row" style="display: block;" id="audio-section">
                                <div class="system-label">🔊 Audio</div>
                                <div class="system-hint" id="audio-status-line">Checking audio output…</div>
                                <div style="display: flex; gap: 8px; align-items: center; margin-top: 8px;">
                                    <span class="system-hint" style="flex: none; min-width: 60px;">Volume</span>
                                    <input type="range" id="audio-volume" min="0" max="100" step="1" value="50" style="flex: 1;" aria-label="Master volume">
                                    <span class="system-hint" id="audio-volume-value" style="flex: none; min-width: 38px; text-align: right;">50%</span>
                                    <button id="btn-audio-mute" class="btn btn-secondary" type="button" style="flex: none; padding: 5px 9px; font-size: 12px;" title="Mute / unmute">🔊 Mute</button>
                                </div>
                                <div style="display: flex; gap: 6px; margin-top: 8px; align-items: center;">
                                    <span class="system-hint" style="flex: none; min-width: 60px;">Output</span>
                                    <select id="audio-output-select" class="form-control" style="flex: 1; min-width: 0;" aria-label="Audio output device">
                                        <option value="">Loading audio outputs…</option>
                                    </select>
                                    <button id="btn-audio-refresh" class="btn btn-secondary" type="button" style="flex: none; padding: 5px 9px; font-size: 12px;" title="Refresh audio devices">🔄</button>
                                </div>
                                <div class="system-hint" style="margin-top: 6px;" id="audio-backend-line"></div>
                            </div>
                        </section>

                        <section class="settings-section" data-settings-panel="deck" id="settings-panel-deck" role="tabpanel">
                            <div class="settings-section-head">
                                <h3>Deck</h3>
                                <p>How the companion talks to NaxusKey, and the settings stored on the deck.</p>
                            </div>
                            <div class="system-row" style="display: block;">
                                <div class="system-label">Deck connection</div>
                                <div class="system-hint" id="transport-status-line">Checking…</div>
                                <div style="display: flex; gap: 6px; margin-top: 8px; flex-wrap: wrap;">
                                    <button id="btn-transport-wifi" class="btn btn-secondary" type="button" style="flex: 1; min-width: 110px;">WiFi (LAN)</button>
                                    <button id="btn-transport-bt" class="btn btn-secondary" type="button" style="flex: 1; min-width: 110px;">Bluetooth + WiFi backup</button>
                                    <button id="btn-transport-bt-only" class="btn btn-secondary" type="button" style="flex: 1; min-width: 110px;">Bluetooth only (WiFi off)</button>
                                </div>
                                <div class="system-hint" style="margin-top: 6px;">
                                    Bluetooth needs no pairing: the companion finds <strong>NaxusKey</strong> and runs the same API over BLE.
                                    Pick <strong>Bluetooth only</strong> to turn the deck's WiFi radio off completely.
                                    The deck switches within a few seconds. Music streaming stays WiFi-only.
                                </div>
                            </div>
                            <div class="system-row" style="display: block;">
                                <div class="system-label">⚙️ Deck settings (WiFi or Bluetooth)</div>
                                <div class="system-hint" id="deck-status-line">Checking…</div>
                                <div style="display: flex; gap: 6px; margin-top: 8px;">
                                    <input type="text" id="deck-wifi-ssid" class="form-control" placeholder="WiFi name (SSID) — clear to forget" style="flex: 1; min-width: 0;" autocomplete="off">
                                </div>
                                <div style="display: flex; gap: 6px; margin-top: 6px;">
                                    <input type="password" id="deck-wifi-pass" class="form-control" placeholder="WiFi password (blank = keep current)" style="flex: 1; min-width: 0;" autocomplete="new-password">
                                </div>
                                <div style="display: flex; gap: 6px; margin-top: 6px;">
                                    <input type="text" id="deck-server-url" class="form-control" placeholder="Server URL (blank = auto / keep current)" style="flex: 1; min-width: 0;" autocomplete="off">
                                </div>
                                <div style="display: flex; gap: 6px; margin-top: 8px; align-items: center;">
                                    <span class="system-hint" style="flex: none; min-width: 74px;">Brightness</span>
                                    <input type="range" id="deck-brightness" min="10" max="100" step="5" value="100" style="flex: 1;">
                                    <span class="system-hint" id="deck-brightness-value" style="flex: none; min-width: 38px; text-align: right;">100%</span>
                                </div>
                                <div style="display: flex; gap: 6px; margin-top: 8px; align-items: center;">
                                    <span class="system-hint" style="flex: none; min-width: 74px;">Background</span>
                                    <input type="color" id="deck-bg-color" value="#0d0f14" style="flex: none; width: 48px; height: 30px; padding: 0; border: none; background: none;">
                                    <label class="system-hint" style="flex: 1; display: flex; gap: 6px; align-items: center; margin: 0;">
                                        <input type="checkbox" id="deck-bg-custom"> Pin this color (else follow the profile)
                                    </label>
                                </div>
                                <div style="display: flex; gap: 6px; margin-top: 8px; flex-wrap: wrap;">
                                    <button id="btn-deck-save" class="btn btn-secondary" type="button" style="flex: 1;">💾 Save to deck</button>
                                    <button id="btn-deck-reboot" class="btn btn-secondary" type="button" style="flex: 1;">🔄 Reboot deck</button>
                                    <button id="btn-deck-cal" class="btn btn-secondary" type="button" style="flex: 1;">🎯 Touch calibration</button>
                                </div>
                                <div class="system-hint" style="margin-top: 6px;">
                                    Stored on the companion and pushed to <strong>NaxusKey</strong> on its next sync — works over Bluetooth too, so no setup portal and no USB cable are needed.
                                </div>
                            </div>
                        </section>

                        <section class="settings-section" data-settings-panel="integrations" id="settings-panel-integrations" role="tabpanel">
                            <div class="settings-section-head">
                                <h3>Integrations</h3>
                                <p>Connect Google Calendar and Spotify for live widgets and actions.</p>
                            </div>
                            <div class="system-row" style="display: block;">
                                <div class="system-label">📅 Google Calendar</div>
                                <div class="system-hint" id="google-status-line">Not connected</div>
                                <div style="display: flex; gap: 6px; margin-top: 8px;">
                                    <input type="text" id="gcal-ical-url" class="form-control" placeholder="Secret iCal URL (easiest — no setup)" style="flex: 1; min-width: 0;">
                                </div>
                                <div class="system-hint" style="margin-top: 4px;">Google Calendar → ⚙ Settings → Integrate calendar → Secret iCal address</div>
                                <div style="display: flex; gap: 6px; margin-top: 8px;">
                                    <input type="text" id="google-client-id" class="form-control" placeholder="Client ID (advanced: OAuth)" style="flex: 1; min-width: 0;">
                                </div>
                                <div style="display: flex; gap: 6px; margin-top: 6px;">
                                    <input type="password" id="google-client-secret" class="form-control" placeholder="Client secret (saved on server only)" style="flex: 1; min-width: 0;">
                                </div>
                                <div style="display: flex; gap: 6px; margin-top: 8px; flex-wrap: wrap;">
                                    <button id="btn-google-save" class="btn btn-secondary" type="button" style="flex: 1;">💾 Save</button>
                                    <button id="btn-google-connect" class="btn btn-secondary" type="button" style="flex: 1;">🔗 Connect</button>
                                    <button id="btn-google-disconnect" class="btn btn-secondary" type="button" style="flex: 1;">⏏ Forget</button>
                                </div>
                            </div>
                            <div class="system-row" style="display: block;">
                                <div class="system-label">🎵 Spotify</div>
                                <div class="system-hint" id="spotify-status-line">Not connected</div>
                                <div class="system-hint" style="margin-top: 4px;">Needs Premium + Spotify open on phone/PC. Get a free Client ID at developer.spotify.com → app → redirect URI below.</div>
                                <div class="system-hint" id="spotify-redirect-line" style="word-break: break-all;"></div>
                                <div style="display: flex; gap: 6px; margin-top: 8px;">
                                    <input type="text" id="spotify-client-id" class="form-control" placeholder="Client ID" style="flex: 1; min-width: 0;">
                                </div>
                                <div style="display: flex; gap: 6px; margin-top: 6px;">
                                    <input type="password" id="spotify-client-secret" class="form-control" placeholder="Client secret (saved on server only)" style="flex: 1; min-width: 0;">
                                </div>
                                <div style="display: flex; gap: 6px; margin-top: 8px; flex-wrap: wrap;">
                                    <button id="btn-spotify-save" class="btn btn-secondary" type="button" style="flex: 1;">💾 Save</button>
                                    <button id="btn-spotify-connect" class="btn btn-secondary" type="button" style="flex: 1;">🔗 Connect</button>
                                    <button id="btn-spotify-disconnect" class="btn btn-secondary" type="button" style="flex: 1;">⏏ Forget</button>
                                </div>
                            </div>
                        </section>

                        <section class="settings-section" data-settings-panel="security" id="settings-panel-security" role="tabpanel">
                            <div class="settings-section-head">
                                <h3>Security &amp; data</h3>
                                <p>LAN pairing token and the local state folder with change history.</p>
                            </div>
                            <div class="system-row" style="display: block;">
                                <div class="system-label">🔒 LAN Security (pairing token)</div>
                                <div class="system-hint" id="api-token-status-line">Checking…</div>
                                <div style="display: flex; gap: 6px; margin-top: 8px;">
                                    <input type="password" id="api-token-input" class="form-control" placeholder="Paste API token (phones / LAN browsers)" style="flex: 1; min-width: 0;">
                                </div>
                                <div style="display: flex; gap: 6px; margin-top: 8px; flex-wrap: wrap;">
                                    <button id="btn-token-save" class="btn btn-secondary" type="button" style="flex: 1;">💾 Save</button>
                                    <button id="btn-token-copy" class="btn btn-secondary" type="button" style="flex: 1;">📋 Copy</button>
                                    <button id="btn-token-regen" class="btn btn-secondary" type="button" style="flex: 1;" title="Works on this PC; re-pair ESP + phones after">🎲 New token</button>
                                </div>
                                <div class="system-hint" style="margin-top: 6px;">ESP: paste the token in the NexusDeck-Setup portal → API token. Same-PC browsers need nothing.</div>
                            </div>
                            <div class="system-row state-collapsible" style="display: block;" id="state-history-section">
                                <button id="btn-toggle-state-history" class="state-toggle" type="button" aria-expanded="false">
                                    <span class="system-label">💾 State folder & history</span>
                                    <span class="state-chevron" aria-hidden="true">▸</span>
                                </button>
                                <div class="state-body" id="state-history-body" hidden>
                                    <div class="system-hint" id="state-dir-line" style="word-break: break-all;">—</div>
                                    <div id="state-files-list" style="margin-top: 6px; font-size: 12px;"></div>
                                    <div id="state-changes-list" style="margin-top: 6px; font-size: 12px; max-height: 130px; overflow-y: auto;"></div>
                                    <div id="state-backups-list" style="margin-top: 6px; font-size: 12px;"></div>
                                </div>
                            </div>
                        </section>
                    </div>
                </div>
            </div>
        `;
        return modal;
    }

    setSettingsTab(name) {
        const tabs = Array.from(document.querySelectorAll('.settings-tab[data-settings-tab]'));
        if (!tabs.length) return;
        let target = name;
        if (!tabs.some((tab) => tab.dataset.settingsTab === target)) {
            target = tabs[0].dataset.settingsTab;
        }
        tabs.forEach((tab) => {
            const active = tab.dataset.settingsTab === target;
            tab.classList.toggle('is-active', active);
            tab.setAttribute('aria-selected', active ? 'true' : 'false');
        });
        document.querySelectorAll('.settings-section[data-settings-panel]').forEach((section) => {
            section.classList.toggle('is-active', section.dataset.settingsPanel === target);
        });
        const content = document.querySelector('.settings-content');
        if (content) content.scrollTop = 0;
        try {
            localStorage.setItem('nexusdeck_settings_tab', target);
        } catch (error) {
            // storage unavailable: tab choice just won't persist
        }
    }

    openSettings(tab) {
        document.body.classList.add('settings-open');
        const button = document.getElementById('btn-settings');
        button?.classList.add('active');
        button?.setAttribute('aria-expanded', 'true');
        let saved = 'general';
        try {
            saved = localStorage.getItem('nexusdeck_settings_tab') || 'general';
        } catch (error) {
            // ignore
        }
        this.setSettingsTab(tab || saved);
        setTimeout(() => document.getElementById('btn-close-settings')?.focus(), 0);
        this.loadSettingsState();
    }

    closeSettings() {
        if (!document.body.classList.contains('settings-open')) return;
        document.body.classList.remove('settings-open');
        const button = document.getElementById('btn-settings');
        button?.classList.remove('active');
        button?.setAttribute('aria-expanded', 'false');
        this.stopAudioPolling();
        button?.focus();
    }

    // ESP32 WS2812 whole-strip control: pushes the master state to the
    // server; the device applies it on the next cycles when the revision
    // changes (see ledmatrix.h ledServerRev). Power off wins over effects.
    createLightPanel() {
        const panel = document.createElement('div');
        panel.id = 'light-panel';
        panel.className = 'light-panel';
        panel.innerHTML = `
            <div class="history-header">
                <div>
                    <p class="panel-kicker">ESP32 <span style="white-space: nowrap;">WS2812B</span> strip</p>
                    <h3>LED Light</h3>
                </div>
                <button id="btn-close-light" class="close-btn" title="Hide panel">×</button>
            </div>
            <div style="padding: 4px 16px 16px;">
                <div class="system-row">
                    <div>
                        <div class="system-label">Power</div>
                        <div class="system-hint">All 64 LEDs on/off at once</div>
                    </div>
                    <label class="switch" title="Toggle the whole strip">
                        <input type="checkbox" id="light-power" checked>
                        <span class="slider"></span>
                    </label>
                </div>
                <div class="system-row" style="display: block;">
                    <div class="system-label">Effect</div>
                    <select id="light-effect" class="form-control" style="margin-top: 6px;">
                        <option value="solid">Solid color</option>
                        <option value="rainbow">Rainbow</option>
                        <option value="breathe">Breathe</option>
                        <option value="chase">Chase</option>
                        <option value="twinkle">Twinkle (sparkles)</option>
                        <option value="confetti">Confetti</option>
                        <option value="comet">Comet</option>
                        <option value="marquee">Marquee banner</option>
                        <option value="fire">Fire</option>
                        <option value="gradient">Flowing gradient</option>
                        <option value="test">Test (walk pixels)</option>
                        <option value="pixel">Single pixel</option>
                        <option value="off">All off</option>
                    </select>
                </div>
                <div class="system-row" style="display: block;">
                    <div class="system-label">Color</div>
                    <div class="color-picker-group" style="margin-top: 6px;">
                        <input type="color" id="light-color" class="color-input" value="#008080">
                        <input type="text" id="light-color-text" class="form-control color-text" value="#008080">
                    </div>
                </div>
                <div class="system-row" style="display: block;">
                    <div class="system-label">Brightness (<span id="light-brightness-val">40</span>)</div>
                    <input type="range" id="light-brightness" class="form-control" min="0" max="80" value="40" style="margin-top: 6px; width: 100%;">
                </div>
                <div class="system-row" style="display: block;">
                    <div class="system-label">Presets</div>
                    <select id="light-preset-select" class="form-control" style="margin-top: 6px;">
                        <option value="">No presets yet — save one</option>
                    </select>
                    <div style="display: flex; gap: 6px; margin-top: 6px; flex-wrap: wrap;">
                        <button id="btn-light-preset-apply" class="btn btn-secondary" type="button" style="flex: 1;">Apply</button>
                        <button id="btn-light-preset-save" class="btn btn-secondary" type="button" title="Save the current effect/color/brightness as a named preset">💾</button>
                        <button id="btn-light-preset-del" class="btn btn-secondary" type="button" title="Delete the selected preset">🗑</button>
                    </div>
                </div>
                <div class="system-row" id="light-index-row" style="display: none;">
                    <div>
                        <div class="system-label">Pixel index</div>
                        <div class="system-hint">0–63, wiring order</div>
                    </div>
                    <input type="number" id="light-index" class="form-control" min="0" max="63" value="0" style="width: 70px; flex: none;">
                </div>
                <div class="system-status" id="light-status-line"></div>
                <div class="system-hint" style="margin-top: 6px;">Applies to the device within ~3 s (next sync). Presets are stored on the server and can also be used by WS2812 buttons — the panel is the standing light control.</div>
            </div>
        `;
        return panel;
    }

    attachLightPanel() {
        const panel = document.getElementById('light-panel');
        if (!panel) return;
        document.getElementById('btn-toggle-light')?.addEventListener('click', () => {
            const open = document.body.classList.toggle('light-open');
            document.getElementById('btn-toggle-light')?.classList.toggle('active', open);
            if (open) {
                this.loadLightState();
                this.refreshLightPresets();
            }
        });
        document.getElementById('btn-close-light')?.addEventListener('click', () => {
            document.body.classList.remove('light-open');
            document.getElementById('btn-toggle-light')?.classList.remove('active');
        });

        const send = (updates) => this.sendLightState({
            power: document.getElementById('light-power')?.checked ?? true,
            mode: document.getElementById('light-effect')?.value || 'solid',
            color: document.getElementById('light-color')?.value || '#008080',
            brightness: parseInt(document.getElementById('light-brightness')?.value, 10) || 0,
            index: parseInt(document.getElementById('light-index')?.value, 10) || 0,
            ...updates
        });
        this.lightPanelState = { power: true, mode: 'solid', color: '#008080', brightness: 40, index: 0 };

        document.getElementById('light-power')?.addEventListener('change', () => {
            this.applyLightIndexVisibility();
            this.lightPanelState.power = document.getElementById('light-power')?.checked ?? true;
            send(this.lightPanelState);
        });
        document.getElementById('light-effect')?.addEventListener('change', () => {
            this.applyLightIndexVisibility();
            this.lightPanelState.mode = document.getElementById('light-effect')?.value || 'solid';
            send(this.lightPanelState);
        });
        document.getElementById('light-color')?.addEventListener('change', () => {
            this.lightPanelState.color = document.getElementById('light-color')?.value || '#008080';
            send(this.lightPanelState);
        });
        const brightness = document.getElementById('light-brightness');
        let lighterTimer = 0;
        brightness?.addEventListener('input', () => {
            document.getElementById('light-brightness-val').textContent = brightness.value;
            clearTimeout(lighterTimer);
            lighterTimer = setTimeout(() => {
                this.lightPanelState.brightness = parseInt(brightness.value, 10) || 0;
                send(this.lightPanelState);
            }, 300);
        });
        document.getElementById('light-index')?.addEventListener('change', () => {
            this.lightPanelState.index = parseInt(document.getElementById('light-index')?.value, 10) || 0;
            send(this.lightPanelState);
        });
        document.getElementById('light-color-text')?.addEventListener('input', (e) => {
            const value = /^#[0-9a-fA-F]{6}$/.test(e.target.value.trim())
                ? e.target.value.trim() : null;
            if (value && document.getElementById('light-color').value !== value) {
                document.getElementById('light-color').value = value;
                this.lightPanelState.color = value;
                send(this.lightPanelState);
            }
        });

        document.getElementById('btn-light-preset-apply')?.addEventListener('click', () => this.applyLightPreset());
        document.getElementById('btn-light-preset-save')?.addEventListener('click', () => this.saveLightPreset());
        document.getElementById('btn-light-preset-del')?.addEventListener('click', () => this.deleteLightPreset());
    }

    applyLightIndexVisibility() {
        const row = document.getElementById('light-index-row');
        const mode = document.getElementById('light-effect')?.value;
        if (row) row.style.display = mode === 'pixel' ? 'flex' : 'none';
    }

    setLightStatus(message) {
        const status = document.getElementById('light-status-line');
        if (status) status.textContent = message || '';
    }

    // Reflect a {power, mode, color, brightness, index} state in the controls.
    applyLightStateToControls(state) {
        const powerInput = document.getElementById('light-power');
        const effect = document.getElementById('light-effect');
        const colorInput = document.getElementById('light-color');
        const colorText = document.getElementById('light-color-text');
        const brightnessInput = document.getElementById('light-brightness');
        const indexInput = document.getElementById('light-index');
        if (powerInput) powerInput.checked = state.power !== false;
        if (effect) effect.value = state.mode || 'solid';
        if (colorInput) colorInput.value = state.color || '#008080';
        if (colorText) colorText.value = state.color || '#008080';
        if (brightnessInput) {
            brightnessInput.value = state.brightness ?? 40;
            const label = document.getElementById('light-brightness-val');
            if (label) label.textContent = String(state.brightness ?? 40);
        }
        if (indexInput) indexInput.value = String(state.index ?? 0);
        this.applyLightIndexVisibility();
    }

    async loadLightState() {
        try {
            const response = await fetch(`${this.actions.serverUrl}/api/led-presets`);
            if (!response.ok) throw new Error(`status ${response.status}`);
            const data = await response.json();
            const current = data.current || {};
            this.lightPanelState = {
                power: current.power !== false,
                mode: current.mode || 'solid',
                color: current.color || '#008080',
                brightness: Number(current.brightness ?? 40),
                index: Number(current.index ?? 0)
            };
            this.applyLightStateToControls(this.lightPanelState);
            this.setLightStatus('');
        } catch (error) {
            this.setLightStatus(`Current state unavailable: ${error.message}`);
        }
    }

    // Saved presets from the server (same list the ESP32 syncs). This is the
    // dedicated lighting control: apply/save/delete without editing a button.
    async refreshLightPresets(selected = '') {
        const sel = document.getElementById('light-preset-select');
        if (!sel) return;
        try {
            const response = await fetch(`${this.actions.serverUrl}/api/led-presets`);
            if (!response.ok) throw new Error(`status ${response.status}`);
            const data = await response.json();
            const presets = Array.isArray(data.presets) ? data.presets : [];
            const wanted = selected || sel.value;
            sel.innerHTML = presets.length
                ? presets.map((preset) => {
                    const name = this.escapeHtml(preset.name);
                    const isSelected = preset.name === wanted ? ' selected' : '';
                    return `<option value="${name}"${isSelected}>${name}</option>`;
                }).join('')
                : '<option value="">No presets yet — 💾 save one</option>';
            if (presets.length) {
                this.setLightStatus(`${presets.length} preset(s) — device applies within ~3 s`);
            }
        } catch (error) {
            sel.innerHTML = '<option value="">Presets unavailable (server offline?)</option>';
            this.setLightStatus(`Presets unavailable: ${error.message}`);
        }
    }

    async applyLightPreset() {
        const name = (document.getElementById('light-preset-select')?.value || '').trim();
        if (!name) return;
        try {
            const response = await fetch(`${this.actions.serverUrl}/api/led-presets`);
            if (!response.ok) throw new Error(`status ${response.status}`);
            const data = await response.json();
            const preset = (data.presets || []).find((item) => item.name === name);
            if (!preset) throw new Error(`preset "${name}" not found`);
            const state = {
                power: true,
                mode: preset.mode || 'solid',
                color: preset.color || '#008080',
                brightness: Number(preset.brightness ?? 40),
                index: Number(preset.index ?? 0)
            };
            await this.sendLightState(state);
            this.applyLightStateToControls(state);
            this.setLightStatus(`Preset applied: ${name}`);
        } catch (error) {
            this.setLightStatus(`Preset not applied: ${error.message}`);
        }
    }

    async saveLightPreset() {
        const name = (prompt('Preset name (e.g. cinema, gaming, chill):') || '').trim();
        if (!name) return;
        const state = this.lightPanelState || {};
        try {
            const response = await fetch(`${this.actions.serverUrl}/api/led-presets`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    op: 'save',
                    name,
                    mode: state.mode || 'solid',
                    color: state.color || '#008080',
                    brightness: Number(state.brightness ?? 40),
                    index: Number(state.index ?? 0)
                })
            });
            const result = await response.json();
            if (!response.ok || !result.success) throw new Error(result.error || 'failed');
            this.setLightStatus(`Preset saved: ${name}`);
            await this.refreshLightPresets(name);
        } catch (error) {
            this.setLightStatus(`Preset save failed: ${error.message}`);
        }
    }

    async deleteLightPreset() {
        const name = (document.getElementById('light-preset-select')?.value || '').trim();
        if (!name) return;
        if (!confirm(`Delete preset "${name}"?`)) return;
        try {
            const response = await fetch(`${this.actions.serverUrl}/api/led-presets`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ op: 'delete', name })
            });
            const result = await response.json();
            if (!response.ok || !result.success) throw new Error(result.error || 'failed');
            this.setLightStatus(`Preset deleted: ${name}`);
            await this.refreshLightPresets();
        } catch (error) {
            this.setLightStatus(`Preset delete failed: ${error.message}`);
        }
    }

    async sendLightState(updates) {
        this.lightPanelState = { ...this.lightPanelState, ...updates };
        try {
            const response = await fetch(`${this.actions.serverUrl}/api/led-state`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(this.lightPanelState)
            });
            const data = await response.json();
            if (!response.ok || !data.success) {
                throw new Error(data.error || `status ${response.status}`);
            }
            this.setLightStatus('');
        } catch (error) {
            this.setLightStatus(`LED state not applied: ${error.message}`);
        }
    }

    // Update check: the companion probes GitHub Releases on startup and every
    // 6 h; /api/update-check returns its cache (force=1 asks GitHub now). The
    // toolbar banner and Settings → Updates row both reflect the result.
    applyUpdateInfo(update) {
        this.updateInfoLoaded = true;
        this.latestUpdate = update && update.available ? update : null;
        const current = update?.current || '';
        const latest = update?.latest || current;
        const available = !!(update && update.available);
        const target = available ? (update.url || update.release_url || '') : '';

        const banner = document.getElementById('btn-update-banner');
        if (banner) {
            if (available) {
                banner.style.display = '';
                const label = document.getElementById('update-banner-label');
                if (label) label.textContent = `Update v${latest}`;
                banner.title = `NexusDeck v${latest} is available${update.name ? ` — ${update.name}` : ''}. Click to download.`;
                banner.dataset.url = target;
            } else {
                banner.style.display = 'none';
                banner.dataset.url = '';
            }
        }

        const statusLine = document.getElementById('update-status-line');
        if (statusLine) {
            if (!update) {
                statusLine.textContent = 'Update status unavailable (companion offline).';
            } else if (update.error) {
                statusLine.textContent = `Could not check GitHub: ${update.error}`;
            } else if (available) {
                statusLine.textContent = `New version available: v${latest} (running v${current})`;
            } else {
                statusLine.textContent = `You're up to date (v${current})`;
            }
        }

        const detailLine = document.getElementById('update-detail-line');
        if (detailLine) {
            const bits = [];
            if (available && update.name) bits.push(update.name);
            if (available && latest) bits.push(`Latest release: v${latest}`);
            if (update?.checked_at) {
                const when = new Date(update.checked_at * 1000);
                if (!Number.isNaN(when.getTime())) {
                    bits.push(`Last checked ${when.toLocaleString()}`);
                }
            }
            detailLine.textContent = bits.join(' · ');
        }

        const currentLabel = document.getElementById('update-current-version');
        if (currentLabel && current) currentLabel.textContent = `v${current}`;
        const downloadBtn = document.getElementById('btn-download-update');
        if (downloadBtn) {
            downloadBtn.style.display = available ? '' : 'none';
            downloadBtn.dataset.url = target;
        }
        return update;
    }

    async checkForUpdates(force = false, options = {}) {
        const { announce = false } = options || {};
        const button = document.getElementById('btn-check-update');
        const statusLine = document.getElementById('update-status-line');
        if (announce) {
            if (button) button.disabled = true;
            if (statusLine) statusLine.textContent = 'Checking GitHub for updates…';
        }
        try {
            const response = await fetch(`${this.actions.serverUrl}/api/update-check${force ? '?force=1' : ''}`);
            if (!response.ok) throw new Error(`HTTP ${response.status}`);
            const data = await response.json();
            if (!data.success || !data.update) {
                throw new Error(data.error || 'Invalid update response');
            }
            const update = this.applyUpdateInfo(data.update);
            if (announce) {
                if (update.available) {
                    this.showToast(`Update available: v${update.latest}`, 5000);
                } else if (update.error) {
                    this.showToast(`Update check failed: ${update.error}`, 4000);
                } else {
                    this.showToast(`NexusDeck is up to date (v${update.current})`, 3000);
                }
            }
            return update;
        } catch (error) {
            if (announce) {
                if (statusLine) statusLine.textContent = `Could not check GitHub: ${error.message}`;
                this.showToast(`Update check failed: ${error.message}`, 4000);
            }
            return null;
        } finally {
            if (button) button.disabled = false;
        }
    }

    async loadSettingsState() {
        const toggle = document.getElementById('system-autostart-toggle');
        const via = document.getElementById('system-autostart-via');
        const status = document.getElementById('system-status-line');
        try {
            const response = await fetch(`${this.actions.serverUrl}/api/system/autostart`);
            const result = await response.json();
            if (!result.success) {
                throw new Error(result.error || 'Failed to load system state');
            }
            if (toggle) {
                toggle.checked = !!result.enabled;
                toggle.disabled = !result.supported;
            }
            if (via) via.textContent = result.via || 'Start automatically at login';
            if (status) {
                status.textContent = result.supported
                    ? `Background startup is ${result.enabled ? 'ON' : 'OFF'} (${result.platform})`
                    : `Background startup not supported here: ${result.via || ''}`;
            }
        } catch (error) {
            if (status) status.textContent = `Settings unavailable: ${error.message}`;
            if (toggle) toggle.disabled = true;
        }
        await this.loadGoogleState();
        await this.loadSpotifyState();
        await this.loadSecurityState();
        await this.loadTransportState();
        await this.loadDeckSettings();
        await this.loadStateAudit();
        await this.loadAudioState();
        this.startAudioPolling();
        if (!this.updateInfoLoaded && this.actions.serverAvailable) {
            await this.checkForUpdates(false);
        }
    }

    startAudioPolling() {
        if (this.audioTimer) return;
        this.audioTimer = setInterval(() => {
            if (document.body.classList.contains('settings-open') && !this.audioSliderDragging) {
                this.loadAudioState(false);
            }
        }, 1500);
    }

    stopAudioPolling() {
        if (this.audioTimer) {
            clearInterval(this.audioTimer);
            this.audioTimer = null;
        }
        if (this.audioDragTimer) {
            clearTimeout(this.audioDragTimer);
            this.audioDragTimer = null;
        }
        this.audioSliderDragging = false;
        this.audioOutputSaving = false;
    }

    async loadAudioState(announce = false) {
        if (!this.actions?.serverUrl) return null;
        try {
            const response = await fetch(`${this.actions.serverUrl}/api/audio/status`);
            const status = await response.json();
            if (!response.ok || !status.success) {
                throw new Error(status.error || `HTTP ${response.status}`);
            }
            this.applyAudioState(status);
            if (announce) this.showToast('Audio devices refreshed', 1800);
            return status;
        } catch (error) {
            this.applyAudioState({
                supported: false,
                error: `Audio unavailable: ${error.message}`
            });
            if (announce) this.showToast(`Audio refresh failed: ${error.message}`, 3000);
            return null;
        }
    }

    applyAudioState(status) {
        this.audioState = status || {};
        const supported = status?.supported !== false && !status?.error;
        const statusLine = document.getElementById('audio-status-line');
        const backendLine = document.getElementById('audio-backend-line');
        const slider = document.getElementById('audio-volume');
        const sliderValue = document.getElementById('audio-volume-value');
        const muteBtn = document.getElementById('btn-audio-mute');
        const outputSelect = document.getElementById('audio-output-select');
        const refreshBtn = document.getElementById('btn-audio-refresh');

        if (!status || status.error) {
            if (statusLine) statusLine.textContent = status?.error || 'Audio control unavailable';
        } else if (status.supported === false) {
            if (statusLine) statusLine.textContent = status.error || 'Audio control unavailable on this system';
        } else {
            const name = status.output_name || status.output_device || 'Default output';
            statusLine.textContent = status.muted
                ? `Output: ${name} — muted`
                : `Output: ${name}`;
        }
        if (backendLine) {
            backendLine.textContent = supported && status?.backend
                ? `Backend: ${status.backend} · ${status.platform || ''}`.replace(/ · $/, '')
                : '';
        }

        if (!supported) {
            [slider, muteBtn, outputSelect].forEach((el) => {
                if (el) el.disabled = true;
            });
            // Keep refresh clickable so the user can retry after installing a
            // Linux audio backend or plugging in a device.
            if (refreshBtn) refreshBtn.disabled = false;
            if (sliderValue) sliderValue.textContent = '—';
            if (outputSelect) outputSelect.innerHTML = '<option value="">Audio unavailable</option>';
            this.audioDeviceSignature = '';
            return;
        }

        if (slider && !this.audioSliderDragging) {
            const volume = Math.max(0, Math.min(100, Number(status.volume) || 0));
            slider.disabled = false;
            slider.value = String(volume);
            if (sliderValue) sliderValue.textContent = `${volume}%`;
        }
        if (muteBtn) {
            muteBtn.disabled = false;
            muteBtn.textContent = status.muted ? '🔇 Unmute' : '🔊 Mute';
            muteBtn.classList.toggle('active', !!status.muted);
        }
        if (refreshBtn) refreshBtn.disabled = false;

        if (outputSelect) {
            const devices = Array.isArray(status.devices) ? status.devices : [];
            const signature = JSON.stringify(devices.map((d) => [d.id, d.name]))
                + `|${status.output_device || ''}`;
            outputSelect.disabled = devices.length === 0 || this.audioOutputSaving;
            if (signature !== this.audioDeviceSignature || !outputSelect.options.length) {
                this.audioDeviceSignature = signature;
                outputSelect.innerHTML = devices.length
                    ? devices.map((device) => {
                        const id = this.escapeHtml(device.id || '');
                        const name = this.escapeHtml(device.name || device.id || 'Audio output');
                        const selected = String(device.id) === String(status.output_device) ? ' selected' : '';
                        return `<option value="${id}" data-name="${name}"${selected}>${name}</option>`;
                    }).join('')
                    : '<option value="">No output devices found</option>';
                if (status.output_device) {
                    outputSelect.value = String(status.output_device);
                }
            }
        }
    }

    async postAudio(endpoint, body, options = {}) {
        if (!this.actions?.serverUrl) return null;
        if (options.keepDragging) this.audioSliderDragging = true;
        const seq = ++this.audioPostSeq;
        try {
            const response = await fetch(`${this.actions.serverUrl}${endpoint}`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(body)
            });
            const result = await response.json();
            if (!response.ok || !result.success) {
                throw new Error(result.error || `HTTP ${response.status}`);
            }
            if (!options.keepDragging) this.audioSliderDragging = false;
            this.audioOutputSaving = false;
            if (seq >= this.audioAppliedSeq) {
                this.audioAppliedSeq = seq;
                this.applyAudioState(result);
            }
            return result;
        } catch (error) {
            if (!options.keepDragging) this.audioSliderDragging = false;
            this.audioOutputSaving = false;
            if (seq >= this.audioAppliedSeq) {
                this.showToast(`Audio: ${error.message}`, 3000);
                await this.loadAudioState(false);
            }
            return null;
        }
    }

    async loadTransportState(quiet = false) {
        const line = document.getElementById('transport-status-line');
        const wifiBtn = document.getElementById('btn-transport-wifi');
        const btBtn = document.getElementById('btn-transport-bt');
        const btOnlyBtn = document.getElementById('btn-transport-bt-only');
        try {
            const response = await fetch(`${this.actions.serverUrl}/api/bt/status`);
            const data = await response.json();
            if (!data.success) throw new Error(data.error || 'status failed');
            const btOnly = data.transport === 'bt' && !!data.bt_only;
            const mode = data.transport !== 'bt' ? 'wifi' : (btOnly ? 'bt_only' : 'bt');
            const bt = data.bt || {};
            this.transportInfo = { mode, bt, deck: data.deck || {} };
            this.updateConnectionStatus();
            if (!line) return;
            if (wifiBtn) wifiBtn.classList.toggle('is-active', mode === 'wifi');
            if (btBtn) btBtn.classList.toggle('is-active', mode === 'bt');
            if (btOnlyBtn) btOnlyBtn.classList.toggle('is-active', mode === 'bt_only');
            const btLabel = btOnly ? 'Bluetooth only (WiFi off)' : 'Bluetooth';
            if (mode === 'wifi') {
                line.textContent = 'Transport: WiFi (LAN) — select Bluetooth to make the BLE link primary';
            } else if (bt.connected) {
                const rtt = bt.last_rtt_ms ? ` · ${bt.last_rtt_ms} ms` : '';
                const fw = bt.fw_tag ? ` · ${bt.fw_tag}` : '';
                const backup = btOnly
                    ? ' · WiFi radio off'
                    : ((data.deck && data.deck.wifi_backup)
                        ? ` · WiFi backup ${data.deck.wifi_backup}`
                        : ' · WiFi backup down');
                line.textContent = `Transport: ${btLabel} — connected to ${bt.device || 'deck'}${rtt}${fw}${backup}`;
            } else if (bt.phase === 'error' || bt.last_error) {
                line.textContent = `Transport: ${btLabel} — waiting (${bt.last_error || 'link error'})`;
            } else {
                line.textContent = `Transport: ${btLabel} — searching for the deck…`;
            }
            this.renderDeckStatus(data.deck, mode);
        } catch (error) {
            this.transportInfo = null;
            this.updateConnectionStatus();
            if (!quiet && line) line.textContent = `Connection status unavailable: ${error.message}`;
        }
    }

    // Footer pill: which link the deck is using right now (Bluetooth / WiFi)
    // and whether it is actually reachable over it.
    updateConnectionStatus() {
        const pill = document.getElementById('connection-status');
        if (!pill) return;
        const icon = pill.querySelector('.connection-icon');
        const label = pill.querySelector('.connection-label');
        const info = this.transportInfo;
        const set = (kind, text, online, title) => {
            pill.dataset.link = kind;
            pill.classList.toggle('is-online', online);
            pill.classList.toggle('is-offline', !online);
            if (icon) icon.textContent = kind === 'bt' ? 'ᛒ' : (kind === 'wifi' ? '📶' : '');
            if (label) label.textContent = text;
            pill.title = title;
        };

        if (!this.actions.serverAvailable || !info) {
            set('none', 'Link unknown', false, 'Companion offline - connection type unavailable');
            return;
        }

        const esp32Online = !!this.esp32Connected;
        if (info.mode === 'wifi') {
            set('wifi', esp32Online ? 'WiFi · connected' : 'WiFi · waiting',
                esp32Online, 'Deck connects over WiFi (LAN)');
            return;
        }

        const bt = info.bt || {};
        const btOnly = info.mode === 'bt_only';
        if (bt.connected) {
            const rtt = bt.last_rtt_ms ? ` · ${Math.round(bt.last_rtt_ms)} ms` : '';
            set('bt', `Bluetooth · connected${rtt}`, true,
                `Deck connected over Bluetooth${bt.device ? ` (${bt.device})` : ''}`
                + (btOnly ? ' - WiFi radio off' : ''));
        } else if (!btOnly && esp32Online && info.deck && info.deck.wifi_backup) {
            set('wifi', 'WiFi backup · connected', true,
                `Bluetooth link down - deck using WiFi backup ${info.deck.wifi_backup}`);
        } else {
            set('bt', 'Bluetooth · searching', false,
                bt.last_error ? `Bluetooth: ${bt.last_error}` : 'Searching for the deck over Bluetooth…');
        }
    }

    renderDeckStatus(deck, mode) {
        const line = document.getElementById('deck-status-line');
        if (!line) return;
        const info = deck || {};
        const name = info.name || 'NaxusKey';
        const link = mode === 'bt' || mode === 'bt_only' ? 'Bluetooth' : 'WiFi';
        if (info.pending) {
            line.textContent = `${name}: settings saved — waiting for the deck to pick them up…`;
            return;
        }
        const wifi = mode === 'bt_only'
            ? 'WiFi radio: off'
            : (info.wifi_configured
                ? `WiFi: ${info.wifi_ssid || 'saved'}`
                : 'WiFi: not set');
        const backup = mode === 'bt'
            ? (info.wifi_backup ? ` · backup ${info.wifi_backup}` : ' · backup down')
            : '';
        line.textContent = `${name} — up to date · ${wifi}${backup} · server ${info.server_url || 'auto'} · ${link} link`;
    }

    async loadDeckSettings() {
        try {
            const response = await fetch(`${this.actions.serverUrl}/api/settings`);
            const settings = await response.json();
            if (!response.ok) throw new Error(settings.error || 'Failed to load settings');
            const ssid = document.getElementById('deck-wifi-ssid');
            const url = document.getElementById('deck-server-url');
            const bg = document.getElementById('deck-bg-color');
            const custom = document.getElementById('deck-bg-custom');
            const bright = document.getElementById('deck-brightness');
            const brightValue = document.getElementById('deck-brightness-value');
            if (ssid && !ssid.value) ssid.value = settings.deck_wifi_ssid || '';
            if (url && !url.value) url.value = settings.deck_server_url_saved ? (settings.deck_server_url || '') : '';
            if (bg) bg.value = settings.deck_bg_color || '#0d0f14';
            if (custom) custom.checked = !!settings.deck_bg_custom;
            const pct = Number(settings.brightness) || 100;
            if (bright) bright.value = String(Math.max(10, Math.min(100, pct)));
            if (brightValue) brightValue.textContent = `${bright ? bright.value : pct}%`;
            this.deckSettingsLoaded = true;
        } catch (error) {
            const line = document.getElementById('deck-status-line');
            if (line) line.textContent = `Deck settings unavailable: ${error.message}`;
        }
    }

    async saveDeckSettings() {
        const read = (id) => (document.getElementById(id)?.value || '').trim();
        const body = {};
        const ssid = read('deck-wifi-ssid');
        const pass = document.getElementById('deck-wifi-pass')?.value || '';
        const url = read('deck-server-url');
        const bg = read('deck-bg-color');
        const custom = !!document.getElementById('deck-bg-custom')?.checked;
        const bright = Number(read('deck-brightness')) || 100;
        if (ssid) body.deck_wifi_ssid = ssid;
        else if (this.deckSettingsLoaded) body.deck_wifi_ssid = '';
        if (pass) body.deck_wifi_pass = pass;
        if (url) body.deck_server_url = url;
        if (bg) body.deck_bg_color = bg;
        body.deck_bg_custom = custom;
        body.brightness = bright;
        try {
            const response = await fetch(`${this.actions.serverUrl}/api/settings`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(body),
            });
            const result = await response.json();
            if (!result.success) throw new Error(result.error || 'Failed to save deck settings');
            const passInput = document.getElementById('deck-wifi-pass');
            if (passInput) passInput.value = '';
            this.showToast('Deck settings saved — the deck applies them on its next sync', 4000);
            await this.loadTransportState(true);
        } catch (error) {
            this.showToast(error.message, 4000);
        }
    }

    async sendDeckCommand(command) {
        try {
            const response = await fetch(`${this.actions.serverUrl}/api/settings`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ deck_command: command }),
            });
            const result = await response.json();
            if (!result.success) throw new Error(result.error || 'Failed to queue the command');
            this.showToast(command === 'reboot'
                ? 'Reboot queued — the deck restarts on its next sync'
                : 'Touch calibration queued — the deck opens it on its next sync', 4000);
            await this.loadTransportState(true);
        } catch (error) {
            this.showToast(error.message, 4000);
        }
    }

    async setTransport(mode) {
        try {
            const bt = mode === 'bt' || mode === 'bt_only';
            const body = { transport: bt ? 'bt' : 'wifi', bt_only: mode === 'bt_only' };
            const response = await fetch(`${this.actions.serverUrl}/api/settings`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(body),
            });
            const result = await response.json();
            if (!result.success) throw new Error(result.error || 'Failed to save transport');
            const message = mode === 'bt_only'
                ? 'Bluetooth only selected — the deck turns WiFi off within a few seconds'
                : (mode === 'bt'
                    ? 'Bluetooth selected — the deck switches within a few seconds'
                    : 'WiFi selected — the deck switches back within a few seconds');
            this.showToast(message, 4000);
            await this.loadTransportState();
        } catch (error) {
            this.showToast(error.message, 3000);
        }
    }

    escapeAttr(value) {
        return this.escapeHtml(value ?? '');
    }

    applyStateHistoryCollapsed() {
        // History is last and collapsible; collapsed by default.
        const collapsed = localStorage.getItem('nexusdeck_state_collapsed') !== '0';
        const body = document.getElementById('state-history-body');
        const toggle = document.getElementById('btn-toggle-state-history');
        const chevron = toggle?.querySelector('.state-chevron');
        if (body) body.hidden = collapsed;
        if (toggle) toggle.setAttribute('aria-expanded', String(!collapsed));
        if (chevron) chevron.textContent = collapsed ? '▸' : '▾';
    }

    async loadStateAudit() {
        const dirLine = document.getElementById('state-dir-line');
        const filesEl = document.getElementById('state-files-list');
        const changesEl = document.getElementById('state-changes-list');
        const backupsEl = document.getElementById('state-backups-list');
        if (!dirLine || !filesEl) return;
        try {
            const response = await fetch(`${this.actions.serverUrl}/api/state/audit`);
            const result = await response.json();
            if (!result.success) {
                throw new Error(result.error || 'State audit failed');
            }
            dirLine.textContent = result.dir || '—';
            filesEl.innerHTML = (result.files || []).map((file) =>
                `<div>📄 ${this.escapeHtml(file.name)} · ${file.size}B · ` +
                `${this.escapeHtml(file.mtime || 'missing')} · <code>${this.escapeHtml(file.sha || '—')}</code></div>`
            ).join('');
            const changes = result.changes || [];
            changesEl.innerHTML = changes.length
                ? changes.slice().reverse().map((entry) =>
                    `<div>• ${this.escapeHtml(entry.at || '')} <b>${this.escapeHtml(entry.kind || '')}</b> ` +
                    `${this.escapeHtml(entry.detail || '')} <span style="opacity:.6">(${this.escapeHtml(entry.by || '')})</span></div>`
                ).join('')
                : '<div style="opacity:.6">No writes recorded yet.</div>';
            const backups = result.backups || {};
            const rows = [];
            for (const [file, names] of Object.entries(backups)) {
                for (const name of (names || []).slice(0, 3)) {
                    rows.push(
                        `<div>🕘 ${this.escapeHtml(name)} ` +
                        `<button class="btn btn-secondary" type="button" style="padding: 2px 8px; font-size: 11px;" ` +
                        `data-restore-file="${this.escapeAttr(file)}" data-restore-backup="${this.escapeAttr(name)}">Restore</button></div>`
                    );
                }
            }
            backupsEl.innerHTML = rows.length ? rows.join('')
                : '<div style="opacity:.6">No backups yet.</div>';
            backupsEl.querySelectorAll('[data-restore-file]').forEach((button) => {
                button.addEventListener('click', () => {
                    this.restoreStateBackup(
                        button.dataset.restoreFile,
                        button.dataset.restoreBackup
                    );
                });
            });
        } catch (error) {
            dirLine.textContent = `State audit unavailable: ${error.message}`;
        }
    }

    async restoreStateBackup(file, backup) {
        if (!confirm(`Restore ${file} from ${backup}? Current version is backed up first.`)) {
            return;
        }
        try {
            const response = await fetch(`${this.actions.serverUrl}/api/state/restore`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ file, backup }),
            });
            const result = await response.json();
            if (!result.success) {
                throw new Error(result.error || 'Restore failed');
            }
            this.showToast(result.message || 'Restored');
            await this.loadStateAudit();
            await this.loadHomeSettings();
        } catch (error) {
            this.showToast(error.message, 3000);
        }
    }

    async loadSecurityState() {
        const line = document.getElementById('api-token-status-line');
        const input = document.getElementById('api-token-input');
        try {
            const response = await fetch(`${this.actions.serverUrl}/api/auth/status`);
            const status = await response.json();
            const saved = (localStorage.getItem('nexusdeck_api_token') || '').trim();
            if (input && !input.value && saved) {
                input.value = saved;
            }
            if (line) {
                if (status.loopback) {
                    line.textContent = 'This browser is trusted (same PC). Phones + ESP need the token below.';
                } else if (saved) {
                    line.textContent = 'Token saved in this browser — API calls authenticated.';
                } else {
                    line.textContent = '⚠️ Paste the API token below (get it from this PC).';
                }
            }
        } catch (error) {
            if (line) line.textContent = `Security status unavailable: ${error.message}`;
        }
    }

    saveApiToken() {
        const input = document.getElementById('api-token-input');
        const token = (input?.value || '').trim();
        if (!token) {
            localStorage.removeItem('nexusdeck_api_token');
            this.showToast('Token cleared in this browser');
        } else {
            localStorage.setItem('nexusdeck_api_token', token);
            this.showToast('Token saved — retry your action');
        }
        this.loadSecurityState();
    }

    async copyApiToken() {
        const input = document.getElementById('api-token-input');
        const token = (input?.value || '').trim()
            || (localStorage.getItem('nexusdeck_api_token') || '').trim();
        if (!token) {
            this.showToast('No token to copy — paste or regenerate one first', 3000);
            return;
        }
        try {
            await navigator.clipboard.writeText(token);
            this.showToast('Token copied — paste it into the ESP portal');
        } catch (error) {
            input?.select?.();
            this.showToast('Copy manually (clipboard blocked)', 3000);
        }
    }

    async regenerateApiToken() {
        if (!confirm('Generate a NEW API token? Re-pair the ESP and phones afterwards.')) {
            return;
        }
        try {
            const response = await fetch(`${this.actions.serverUrl}/api/auth/regenerate`, { method: 'POST' });
            const result = await response.json();
            if (!result.success) {
                throw new Error(result.error || 'Regenerate failed (needs this PC)');
            }
            localStorage.setItem('nexusdeck_api_token', result.api_token);
            const input = document.getElementById('api-token-input');
            if (input) input.value = result.api_token;
            this.showToast('New token active — re-pair your devices');
            this.loadSecurityState();
        } catch (error) {
            this.showToast(error.message, 3000);
        }
    }

    async loadGoogleState() {
        const line = document.getElementById('google-status-line');
        const idInput = document.getElementById('google-client-id');
        try {
            const [statusRes, settingsRes] = await Promise.all([
                fetch(`${this.actions.serverUrl}/api/google/status`),
                fetch(`${this.actions.serverUrl}/api/settings`),
            ]);
            const status = await statusRes.json();
            const settings = (await settingsRes.json()).settings || {};
            if (idInput && !idInput.value) {
                idInput.value = settings.google_client_id || '';
            }
            if (line) {
                line.textContent = status.method === 'ical'
                    ? '✅ Connected via calendar link — ESP buttons can show events'
                    : (status.connected
                        ? '✅ Connected via Google login — ESP buttons can show events'
                        : (status.client_configured
                            ? 'Client saved — press Connect to link your account'
                            : 'Not connected — paste the secret iCal URL and Save'));
            }
        } catch (error) {
            if (line) line.textContent = `Google status unavailable: ${error.message}`;
        }
    }

    async saveGoogleClient() {
        const id = document.getElementById('google-client-id')?.value.trim() || '';
        const secret = document.getElementById('google-client-secret')?.value.trim() || '';
        const icalUrl = document.getElementById('gcal-ical-url')?.value.trim() || '';
        const patch = {};
        if (icalUrl) {
            if (!/^https?:\/\//i.test(icalUrl)) {
                this.showToast('The calendar link must start with http(s)://', 3000);
                return;
            }
            patch.gcal_ical_url = icalUrl;
        }
        if (id) patch.google_client_id = id;
        if (secret) patch.google_client_secret = secret;
        if (!Object.keys(patch).length) {
            this.showToast('Paste the secret iCal URL first (easiest)', 3000);
            return;
        }
        const response = await fetch(`${this.actions.serverUrl}/api/settings`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(patch),
        });
        const result = await response.json();
        if (!result.success) {
            throw new Error(result.error || 'Failed to save Google client');
        }
        const secretInput = document.getElementById('google-client-secret');
        if (secretInput) secretInput.value = '';
        this.showToast('Google client saved');
        await this.loadGoogleState();
    }

    async connectGoogle() {
        try {
            await this.saveGoogleClient();
        } catch (error) {
            this.showToast(error.message, 3000);
            return;
        }
        try {
            const response = await fetch(`${this.actions.serverUrl}/api/google/auth-url`);
            const result = await response.json();
            if (!result.success) {
                throw new Error(result.error || 'Failed to start Google login');
            }
            window.open(result.url, '_blank', 'noopener,noreferrer');
            this.showToast('Approve in the Google tab, then reopen Settings to refresh', 4000);
        } catch (error) {
            this.showToast(error.message, 3000);
        }
    }

    async disconnectGoogle() {
        try {
            const response = await fetch(`${this.actions.serverUrl}/api/google/disconnect`, { method: 'POST' });
            const result = await response.json();
            if (!result.success) {
                throw new Error(result.error || 'Failed to disconnect');
            }
            this.showToast('Google Calendar disconnected');
            await this.loadGoogleState();
        } catch (error) {
            this.showToast(error.message, 3000);
        }
    }

    async loadSpotifyState() {
        const line = document.getElementById('spotify-status-line');
        const idInput = document.getElementById('spotify-client-id');
        const redirectLine = document.getElementById('spotify-redirect-line');
        try {
            const [statusRes, settingsRes] = await Promise.all([
                fetch(`${this.actions.serverUrl}/api/spotify/status`),
                fetch(`${this.actions.serverUrl}/api/settings`),
            ]);
            const status = await statusRes.json();
            const settings = (await settingsRes.json()).settings || {};
            if (idInput && !idInput.value) {
                idInput.value = settings.spotify_client_id || '';
            }
            if (redirectLine) {
                redirectLine.textContent =
                    `Redirect URI for Spotify dashboard: ${this.actions.serverUrl}/api/spotify/callback`;
            }
            if (line) {
                line.textContent = status.connected
                    ? '✅ Connected — ESP buttons can control + show playback'
                    : (status.client_configured
                        ? 'Client saved — press Connect to link your account'
                        : 'Not connected — create an app at developer.spotify.com first');
            }
        } catch (error) {
            if (line) line.textContent = `Spotify status unavailable: ${error.message}`;
        }
    }

    async saveSpotifyClient() {
        const id = document.getElementById('spotify-client-id')?.value.trim() || '';
        const secret = document.getElementById('spotify-client-secret')?.value.trim() || '';
        if (!id) {
            this.showToast('Paste the Spotify client ID first', 3000);
            return;
        }
        const patch = { spotify_client_id: id };
        if (secret) patch.spotify_client_secret = secret;
        const response = await fetch(`${this.actions.serverUrl}/api/settings`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(patch),
        });
        const result = await response.json();
        if (!result.success) {
            throw new Error(result.error || 'Failed to save Spotify client');
        }
        const secretInput = document.getElementById('spotify-client-secret');
        if (secretInput) secretInput.value = '';
        this.showToast('Spotify client saved');
        await this.loadSpotifyState();
    }

    async connectSpotify() {
        try {
            await this.saveSpotifyClient();
        } catch (error) {
            this.showToast(error.message, 3000);
            return;
        }
        try {
            const response = await fetch(`${this.actions.serverUrl}/api/spotify/auth-url`);
            const result = await response.json();
            if (!result.success) {
                throw new Error(result.error || 'Failed to start Spotify login');
            }
            window.open(result.url, '_blank', 'noopener,noreferrer');
            this.showToast('Approve in the Spotify tab, then reopen Settings to refresh', 4000);
        } catch (error) {
            this.showToast(error.message, 3000);
        }
    }

    async disconnectSpotify() {
        try {
            const response = await fetch(`${this.actions.serverUrl}/api/spotify/disconnect`, { method: 'POST' });
            const result = await response.json();
            if (!result.success) {
                throw new Error(result.error || 'Failed to disconnect');
            }
            this.showToast('Spotify disconnected');
            await this.loadSpotifyState();
        } catch (error) {
            this.showToast(error.message, 3000);
        }
    }

    createHistoryPanel() {
        const panel = document.createElement('div');
        panel.id = 'action-history-panel';
        panel.className = 'action-history-panel';
        panel.innerHTML = `
            <div class="history-header">
                <div>
                    <p class="panel-kicker">Activity</p>
                    <h3>Action History</h3>
                </div>
                <div style="display: flex; gap: 6px;">
                    <button id="btn-clear-history" class="close-btn" title="Clear history">⌫</button>
                    <button id="btn-close-history" class="close-btn" title="Hide panel">×</button>
                </div>
            </div>
            <div id="action-history-list" class="action-history-list">
                <p class="history-empty">No actions yet. Press a key to run one.</p>
            </div>
        `;
        return panel;
    }

    attachEventListeners() {
        // Quick profile switcher (view mode): switches the shared server
        // profile exactly like the ESP32 home-page slot buttons do, then
        // reloads so the deck picks up the newly active profile.
        document.getElementById('view-profile-select')?.addEventListener('change', async (event) => {
            const name = event.target.value;
            if (!name || !this.actions.serverUrl) return;
            try {
                const response = await fetch(`${this.actions.serverUrl}/api/execute-action`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        actionType: 'switch_profile',
                        actionData: JSON.stringify({ name })
                    })
                });
                if (!response.ok) throw new Error(`switch failed (${response.status})`);
                location.reload();
            } catch (error) {
                console.warn('Profile switch failed:', error);
                this.showNotification('Switch failed', String(error.message || error));
            }
        });

        // Toggle mode
        document.getElementById('btn-toggle-mode')?.addEventListener('click', () => {
            this.toggleMode();
        });

        document.getElementById('btn-toggle-theme')?.addEventListener('click', () => {
            this.applyTheme(this.theme === 'dark' ? 'light' : 'dark');
        });

// Removed: Deck size change listener

        // Save profile
        document.getElementById('btn-save-profile')?.addEventListener('click', () => {
            this.profiles.saveCurrentProfile();
            this.showToast('Profile saved successfully');
        });

        // Clear deck
        document.getElementById('btn-clear-deck')?.addEventListener('click', () => {
            if (confirm('Clear all buttons?')) {
                this.deck.clear();
            }
        });

        // Export/Import
        document.getElementById('btn-export-profile')?.addEventListener('click', () => {
            this.profiles.exportProfileToFile();
        });

        document.getElementById('btn-import-profile')?.addEventListener('click', () => {
            document.getElementById('file-import-profile')?.click();
        });

        document.getElementById('file-import-profile')?.addEventListener('change', async (e) => {
            const file = e.target.files[0];
            if (file) {
                try {
                    const profile = await this.profiles.importProfileFromFile(file);
                    this.refreshProfilesList();
                    this.showToast('Profile imported successfully');
                } catch (error) {
                    alert('Failed to import profile: ' + error.message);
                }
            }
        });

        // Inspector controls
        document.getElementById('btn-close-inspector')?.addEventListener('click', () => {
            this.closeInspector();
        });

        document.getElementById('btn-apply-changes')?.addEventListener('click', () => {
            this.applyButtonChanges();
        });

        document.getElementById('btn-test-action')?.addEventListener('click', () => {
            this.testButtonAction();
        });

        document.getElementById('btn-autofill')?.addEventListener('click', () => {
            if (this.autoFillLabelIcon(true)) {
                this.showToast('Name & icon filled from the action');
            } else {
                this.showToast('Nothing to fill — pick an action first', 2500);
            }
        });

        // Action type change
        document.getElementById('select-action-type')?.addEventListener('change', (e) => {
            this.updateActionConfig(e.target.value);
        });

        // Button span (merge/split grid cells)
        const spanChanged = () => {
            this.updateSpanHint();
            const cols = parseInt(document.getElementById('input-col-span')?.value, 10) || 1;
            const rows = parseInt(document.getElementById('input-row-span')?.value, 10) || 1;
            this.applySelectedButtonSize(cols, rows);
        };
        document.getElementById('input-col-span')?.addEventListener('change', spanChanged);
        document.getElementById('input-row-span')?.addEventListener('change', spanChanged);
        document.getElementById('btn-split-button')?.addEventListener('click', () => {
            this.splitSelectedButton();
        });

        // Color picker sync
        const colorInput = document.getElementById('input-color');
        const colorText = document.getElementById('input-color-text');

        colorInput?.addEventListener('input', (e) => {
            colorText.value = e.target.value;
        });

        colorText?.addEventListener('input', (e) => {
            colorInput.value = e.target.value;
        });

        // Color presets
        document.querySelectorAll('.color-preset').forEach(btn => {
            btn.addEventListener('click', () => {
                const color = btn.dataset.color;
                colorInput.value = color;
                colorText.value = color;
            });
        });

        // Profile background color (applies + syncs to ESP32)
        const profileBg = document.getElementById('profile-bg-color');
        const profileBgText = document.getElementById('profile-bg-color-text');
        profileBg?.addEventListener('input', (e) => {
            this.applyProfileBg(e.target.value, profileBg);
        });
        profileBg?.addEventListener('change', () => {
            this.showToast('Background sent — syncs to ESP32');
        });
        profileBgText?.addEventListener('input', (e) => {
            this.applyProfileBg(e.target.value, profileBgText);
        });

        // Button click for editing
        this.deck.container.addEventListener('buttonClick', (e) => {
            if (this.editorMode === 'studio') {
                this.openInspector(e.detail.button);
            } else {
                this.actions.executeAction(e.detail.button);
            }
        });

        // New profile
        document.getElementById('btn-new-profile')?.addEventListener('click', () => {
            const name = prompt('Enter profile name:');
            if (name) {
                const profile = this.profiles.createProfile(name);
                if (profile) {
                    this.refreshProfilesList();
                    this.showToast('Profile created');
                }
            }
        });

        // Home page settings (city/country/prayer method for ESP32 home screen)
        document.getElementById('btn-save-home')?.addEventListener('click', () => {
            this.saveHomeSettings();
        });
        document.getElementById('home-brightness')?.addEventListener('input', (e) => {
            const label = document.getElementById('home-brightness-val');
            if (label) label.textContent = e.target.value;
        });
        this.loadHomeSettings();

        this.deck.container.addEventListener('action:serverStatus', (e) => {
            this.updateServerStatus(e.detail.available);
            if (e.detail.available) {
                this.pollDeviceStatus();
                if (!this.updateInfoLoaded) this.checkForUpdates(false);
            }
        });

        this.deck.container.addEventListener('action:historyUpdated', () => {
            this.refreshActionHistory();
        });

        this.deck.container.addEventListener('profile:profileLoaded', () => {
            this.refreshProfilesList();
            this.refreshHomeSlots();
        });

        ['profileSaved', 'profileCreated', 'profileDeleted', 'profileImported'].forEach((eventName) => {
            this.deck.container.addEventListener(`profile:${eventName}`, () => {
                this.refreshProfilesList();
                this.refreshHomeSlots();
            });
        });

        this.deck.container.addEventListener('profile:profileRenamed', (e) => {
            this.refreshProfilesList();
            const { oldName, newName } = e.detail || {};
            this.refreshHomeSlots(oldName && newName ? { [oldName]: newName } : null);
        });

        document.getElementById('btn-clear-history')?.addEventListener('click', () => {
            this.actions.clearHistory();
            this.refreshActionHistory();
        });

        document.getElementById('btn-toggle-history')?.addEventListener('click', () => {
            const open = document.body.classList.toggle('history-open');
            document.getElementById('btn-toggle-history')?.classList.toggle('active', open);
        });

        document.getElementById('btn-close-history')?.addEventListener('click', () => {
            document.body.classList.remove('history-open');
            document.getElementById('btn-toggle-history')?.classList.remove('active');
        });

        document.getElementById('btn-settings')?.addEventListener('click', () => {
            this.openSettings();
        });

        document.querySelectorAll('.settings-tab[data-settings-tab]').forEach((tab) => {
            tab.addEventListener('click', () => this.setSettingsTab(tab.dataset.settingsTab));
        });

        document.getElementById('settings-modal')?.addEventListener('click', (event) => {
            if (event.target === event.currentTarget || event.target.dataset.closeSettings !== undefined) {
                this.closeSettings();
            }
        });

        document.addEventListener('keydown', (event) => {
            if (event.key === 'Escape' && document.body.classList.contains('settings-open')) {
                event.preventDefault();
                this.closeSettings();
            }
        });

        this.applyStateHistoryCollapsed();
        document.getElementById('btn-toggle-state-history')?.addEventListener('click', () => {
            const collapsed = localStorage.getItem('nexusdeck_state_collapsed') !== '0';
            localStorage.setItem('nexusdeck_state_collapsed', collapsed ? '0' : '1');
            this.applyStateHistoryCollapsed();
        });

        document.getElementById('btn-close-settings')?.addEventListener('click', () => {
            this.closeSettings();
        });

        // Settings audio controls
        const audioSlider = document.getElementById('audio-volume');
        audioSlider?.addEventListener('input', (e) => {
            this.audioSliderDragging = true;
            const value = parseInt(e.target.value, 10) || 0;
            const label = document.getElementById('audio-volume-value');
            if (label) label.textContent = `${value}%`;
            if (this.audioDragTimer) clearTimeout(this.audioDragTimer);
            this.audioDragTimer = setTimeout(() => {
                this.postAudio('/api/audio/volume', { level: value }, { keepDragging: true });
            }, 120);
        });
        audioSlider?.addEventListener('change', (e) => {
            const value = parseInt(e.target.value, 10) || 0;
            if (this.audioDragTimer) {
                clearTimeout(this.audioDragTimer);
                this.audioDragTimer = null;
            }
            this.audioSliderDragging = false;
            this.postAudio('/api/audio/volume', { level: value });
        });
        document.getElementById('btn-audio-mute')?.addEventListener('click', () => {
            this.postAudio('/api/audio/volume', { toggle_mute: true });
        });
        document.getElementById('audio-output-select')?.addEventListener('change', (e) => {
            const deviceId = e.target.value;
            if (!deviceId) return;
            const option = e.target.selectedOptions?.[0];
            this.audioOutputSaving = true;
            e.target.disabled = true;
            this.postAudio('/api/audio/output', {
                device_id: deviceId,
                device_name: option?.dataset?.name || undefined
            });
        });
        document.getElementById('btn-audio-refresh')?.addEventListener('click', () => {
            this.loadAudioState(true);
        });

        document.getElementById('btn-update-banner')?.addEventListener('click', (event) => {
            event.stopPropagation();
            const target = this.latestUpdate?.url || this.latestUpdate?.release_url
                || event.currentTarget.dataset.url;
            if (target) window.open(target, '_blank', 'noopener');
        });

        document.getElementById('btn-check-update')?.addEventListener('click', () => {
            this.checkForUpdates(true, { announce: true });
        });

        document.getElementById('btn-download-update')?.addEventListener('click', (event) => {
            const target = this.latestUpdate?.url || this.latestUpdate?.release_url
                || event.currentTarget.dataset.url;
            if (target) window.open(target, '_blank', 'noopener');
        });

        document.getElementById('system-autostart-toggle')?.addEventListener('change', async (e) => {
            const toggle = e.target;
            toggle.disabled = true;
            try {
                const response = await fetch(`${this.actions.serverUrl}/api/system/autostart`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ enabled: toggle.checked })
                });
                const result = await response.json();
                if (!result.success) {
                    throw new Error(result.error || 'Failed to update background startup');
                }
                this.showToast(result.message || 'Background startup updated');
            } catch (error) {
                toggle.checked = !toggle.checked;
                this.showToast(error.message, 3000);
            } finally {
                this.loadSettingsState();
            }
        });

        document.getElementById('btn-token-save')?.addEventListener('click', () => {
            this.saveApiToken();
        });

        document.getElementById('btn-token-copy')?.addEventListener('click', () => {
            this.copyApiToken();
        });

        document.getElementById('btn-token-regen')?.addEventListener('click', () => {
            this.regenerateApiToken();
        });

        document.getElementById('btn-google-save')?.addEventListener('click', async () => {
            try {
                await this.saveGoogleClient();
            } catch (error) {
                this.showToast(error.message, 3000);
            }
        });

        document.getElementById('btn-google-connect')?.addEventListener('click', () => {
            this.connectGoogle();
        });

        document.getElementById('btn-google-disconnect')?.addEventListener('click', () => {
            this.disconnectGoogle();
        });

        document.getElementById('btn-spotify-save')?.addEventListener('click', async () => {
            try {
                await this.saveSpotifyClient();
            } catch (error) {
                this.showToast(error.message, 3000);
            }
        });

        document.getElementById('btn-spotify-connect')?.addEventListener('click', () => {
            this.connectSpotify();
        });

        document.getElementById('btn-spotify-disconnect')?.addEventListener('click', () => {
            this.disconnectSpotify();
        });

        document.getElementById('btn-quit-server')?.addEventListener('click', async () => {
            if (!confirm('Stop the companion server? The simulator will go offline until you start it again.')) {
                return;
            }
            try {
                await fetch(`${this.actions.serverUrl}/api/system/exit`, { method: 'POST' });
                this.showToast('Server stopped');
            } catch (error) {
                this.showToast('Server stopped');
            }
        });

        document.getElementById('btn-transport-wifi')?.addEventListener('click', () => {
            this.setTransport('wifi');
        });

        document.getElementById('btn-transport-bt')?.addEventListener('click', () => {
            this.setTransport('bt');
        });

        document.getElementById('btn-transport-bt-only')?.addEventListener('click', () => {
            this.setTransport('bt_only');
        });

        document.getElementById('btn-deck-save')?.addEventListener('click', () => {
            this.saveDeckSettings();
        });

        document.getElementById('btn-deck-reboot')?.addEventListener('click', () => {
            this.sendDeckCommand('reboot');
        });

        document.getElementById('btn-deck-cal')?.addEventListener('click', () => {
            this.sendDeckCommand('calibrate_touch');
        });

        document.getElementById('deck-brightness')?.addEventListener('input', (event) => {
            const out = document.getElementById('deck-brightness-value');
            if (out) out.textContent = `${event.target.value}%`;
        });

        this.setupIconPicker();
        this.setupInspectorPreviewListeners();
        this.renderPresetTemplates();
        this.refreshProfilesList();
        this.refreshActionHistory();
        this.startDeviceStatusPolling();
    }

    setupIconPicker() {
        const picker = document.getElementById('icon-picker');
        if (!picker) return;

        const renderGrid = (filter = '') => {
            const query = filter.trim().toLowerCase();
            const matches = this.iconPresets.filter((preset) => {
                const icon = typeof preset === 'string' ? preset : preset.i;
                const name = typeof preset === 'string' ? icon : (preset.n || '');
                return !query || name.includes(query) || icon.includes(query);
            });
            const grid = picker.querySelector('.icon-preset-grid');
            if (grid) {
                grid.innerHTML = matches.map((preset) => {
                    const icon = typeof preset === 'string' ? preset : preset.i;
                    const name = typeof preset === 'string' ? icon : (preset.n || icon);
                    const safe = this.escapeHtml(icon);
                    return `<button type="button" class="icon-preset-btn" data-icon="${safe}" title="${this.escapeHtml(name)}">${icon}</button>`;
                }).join('') || '<span class="text-muted">No icons match</span>';
            }
        };

        picker.innerHTML = `
            <input type="text" class="form-control icon-preset-filter" placeholder="🔍 Search icons…" aria-label="Search icons">
            <div class="icon-preset-grid"></div>
        `;
        renderGrid();
        picker.querySelector('.icon-preset-filter')?.addEventListener('input', (e) => {
            renderGrid(e.target.value);
        });

        picker.addEventListener('click', (event) => {
            const button = event.target.closest('.icon-preset-btn');
            if (!button) return;
            const iconInput = document.getElementById('input-icon');
            if (iconInput) {
                iconInput.value = button.dataset.icon;
                this.updateButtonPreview();
            }
        });
    }

    setupInspectorPreviewListeners() {
        ['input-label', 'input-icon', 'input-color', 'input-color-text'].forEach((id) => {
            document.getElementById(id)?.addEventListener('input', () => this.updateButtonPreview());
        });
    }

    updateButtonPreview() {
        const preview = document.getElementById('button-preview');
        if (!preview) return;

        const label = document.getElementById('input-label')?.value || '';
        const icon = document.getElementById('input-icon')?.value || '';
        const colorText = document.getElementById('input-color-text')?.value || '#1a1a2e';
        const face = preview.querySelector('.button-preview-face');
        const iconEl = preview.querySelector('.button-preview-icon');
        const labelEl = preview.querySelector('.button-preview-label');
        const noteEl = preview.querySelector('.button-preview-note');

        if (face) {
            face.style.background = colorText.startsWith('#') || colorText.startsWith('linear-gradient')
                ? colorText
                : '#1a1a2e';
        }
        if (iconEl) iconEl.textContent = icon || '◻';
        if (labelEl) labelEl.textContent = label || 'Label';

        if (noteEl) {
            const warnings = [];
            if (colorText.includes('gradient')) {
                warnings.push('Gradient shows as solid color on CYD display');
            }
            if (icon && icon.length > 4 && !/[\u{1F300}-\u{1FAFF}]/u.test(icon)) {
                warnings.push('Long text icons are truncated on CYD');
            }
            noteEl.textContent = warnings.join(' · ');
            noteEl.style.display = warnings.length ? 'block' : 'none';
        }
    }

    startDeviceStatusPolling() {
        this.pollDeviceStatus();
        if (this.deviceStatusTimer) {
            clearInterval(this.deviceStatusTimer);
        }
        this.deviceStatusTimer = setInterval(() => this.pollDeviceStatus(), 5000);
        // The BLE link state changes without any user action (deck reboot,
        // out of range), so the transport row refreshes on its own timer.
        this.loadTransportState(true);
        if (this.transportTimer) {
            clearInterval(this.transportTimer);
        }
        this.transportTimer = setInterval(() => this.loadTransportState(true), 4000);
    }

    async pollDeviceStatus() {
        if (!this.actions.serverAvailable) {
            this.updateEsp32Status(null);
            return;
        }

        try {
            const response = await fetch(`${this.actions.serverUrl}/api/device-status`);
            if (!response.ok) return;
            const data = await response.json();
            this.updateEsp32Status(data.esp32 || null);

            // Auto-sync profile if changed on server/ESP32 (pull only)
            if (data.profile_name && data.profile_name !== this.profiles.currentProfile?.name) {
                console.log('Profile change detected, syncing...');
                this.profiles.loadProfile(data.profile_name, { push: false });
            }
        } catch (error) {
            this.updateEsp32Status(null);
        }
    }

    updateEsp32Status(esp32State) {
        this.esp32Connected = !!(esp32State && esp32State.connected);
        this.updateConnectionStatus();
        const pill = document.getElementById('esp32-status');
        if (!pill) return;

        if (!esp32State) {
            pill.classList.remove('is-online');
            pill.classList.add('is-offline');
            pill.textContent = 'ESP32 offline';
            pill.title = 'ESP32 hardware sync';
            return;
        }

        const connected = !!esp32State.connected;
        if (!esp32State.last_sync) {
            pill.classList.toggle('is-online', connected);
            pill.classList.toggle('is-offline', !connected);
            pill.textContent = connected ? 'ESP32 online' : 'ESP32 not synced';
            const seen = esp32State.seconds_since_seen != null
                ? `Deck seen ${Math.round(esp32State.seconds_since_seen)}s ago`
                : '';
            pill.title = connected ? (seen || 'Deck connected') : 'No ESP32 sync detected yet';
            return;
        }

        pill.classList.toggle('is-online', connected);
        pill.classList.toggle('is-offline', !connected);

        const ago = esp32State.seconds_ago != null ? `${Math.round(esp32State.seconds_ago)}s ago` : '';
        const profile = esp32State.profile_name ? ` · ${esp32State.profile_name}` : '';
        if (connected) {
            const seen = esp32State.seconds_since_seen != null
                ? ` · deck seen ${Math.round(esp32State.seconds_since_seen)}s ago`
                : '';
            pill.textContent = `ESP32 synced ${ago}${profile}`;
            pill.title = `Last hardware sync: ${esp32State.last_sync}${seen}`;
        } else {
            pill.textContent = `ESP32 stale ${ago}`;
            pill.title = `Last hardware sync: ${esp32State.last_sync}`;
        }
    }

    updateServerStatus(available) {
        const pill = document.getElementById('server-status');
        if (!pill) return;
        pill.classList.toggle('is-online', !!available);
        pill.classList.toggle('is-offline', !available);
        pill.textContent = available ? 'Companion online' : 'Companion offline';
    }

    renderPresetTemplates() {
        const container = document.getElementById('preset-templates-list');
        if (!container) return;

        container.innerHTML = this.presetFiles.map((preset) =>
            `<button type="button" class="preset-template-btn" data-file="${preset.file}">${this.escapeHtml(preset.label)}</button>`
        ).join('');

        container.querySelectorAll('.preset-template-btn').forEach((button) => {
            button.addEventListener('click', () => this.importPresetTemplate(button.dataset.file));
        });
    }

    async importPresetTemplate(fileName) {
        try {
            const candidates = [
                `${this.actions.serverUrl}/presets/${fileName}`,
                `./presets/${fileName}`,
                `presets/${fileName}`
            ];

            let response = null;
            for (const url of candidates) {
                try {
                    const attempt = await fetch(url);
                    if (attempt.ok) {
                        response = attempt;
                        break;
                    }
                } catch (error) {
                    // Try next candidate
                }
            }

            if (!response) {
                throw new Error('Preset file not found');
            }

            const profile = await response.json();
            const imported = this.profiles.importProfile(JSON.stringify(profile));
            if (imported) {
                this.profiles.loadProfile(imported);
                this.refreshProfilesList();
                this.showToast(`Loaded template: ${imported.name}`);
            }
        } catch (error) {
            this.showToast(`Failed to load template: ${error.message}`, 3000);
        }
    }

    refreshActionHistory() {
        const history = this.actions.getHistory(20);

        const badge = document.getElementById('history-badge');
        if (badge) {
            const total = this.actions.actionHistory.length;
            badge.style.display = total ? 'inline-grid' : 'none';
            badge.textContent = total > 99 ? '99+' : total;
        }
        document.getElementById('btn-toggle-history')?.classList.toggle(
            'has-error', history.some((entry) => entry.status === 'error'));

        const list = document.getElementById('action-history-list');
        if (!list) return;

        if (!history.length) {
            list.innerHTML = '<p class="history-empty">No actions yet. Press a key to run one.</p>';
            return;
        }

        list.innerHTML = history.map((entry) => {
            const time = new Date(entry.timestamp).toLocaleTimeString();
            const statusClass = entry.status === 'success' ? 'is-success' : 'is-error';
            const label = this.escapeHtml(entry.buttonLabel || `Key ${entry.buttonIndex + 1}`);
            const type = this.escapeHtml(entry.actionType || 'unknown');
            const detail = entry.error ? `<span class="history-error">${this.escapeHtml(entry.error)}</span>` : '';
            return `
                <div class="history-item ${statusClass}">
                    <div class="history-row">
                        <strong>${label}</strong>
                        <span class="history-time">${time}</span>
                    </div>
                    <div class="history-meta">${type}${detail}</div>
                </div>
            `;
        }).join('');
    }

    applyTheme(theme) {
        this.theme = theme === 'light' ? 'light' : 'dark';
        document.body.classList.toggle('theme-light', this.theme === 'light');
        localStorage.setItem('streamdeck_theme', this.theme);

        const button = document.getElementById('btn-toggle-theme');
        if (button) {
            const lightMode = this.theme === 'light';
            button.title = lightMode ? 'Switch to dark mode' : 'Switch to light mode';
            button.setAttribute('aria-label', button.title);
            button.querySelector('.icon').textContent = lightMode ? '☾' : '☀';
            button.querySelector('.label').textContent = lightMode ? 'Night' : 'Day';
        }
    }

    toggleMode() {
        this.editorMode = this.editorMode === 'player' ? 'studio' : 'player';
        const studioContainer = document.getElementById('studio-container');
        const toggleBtn = document.getElementById('btn-toggle-mode');

        const isStudio = this.editorMode === 'studio';
        studioContainer.classList.toggle('studio-hidden', !isStudio);
        document.body.classList.toggle('studio-open', isStudio);
        toggleBtn.classList.toggle('active', isStudio);
        toggleBtn.querySelector('.label').textContent = isStudio ? 'Player' : 'Studio';
        const hint = document.querySelector('.footer-hint');
        if (hint) {
            hint.innerHTML = isStudio
                ? '<kbd>Esc</kbd> close inspector · click a key to edit'
                : '<kbd>Ctrl</kbd>+<kbd>E</kbd> studio · <kbd>Ctrl</kbd>+<kbd>S</kbd> save · click a key to run';
        }
        if (!isStudio) {
            this.closeInspector();
        }
    }

    openInspector(button) {
        if (!button || button.covered) return;
        this.selectedButton = button;
        const inspector = document.getElementById('inspector-panel');
        const emptyState = inspector.querySelector('.inspector-empty');
        const editor = inspector.querySelector('.inspector-editor');

        emptyState.style.display = 'none';
        editor.style.display = 'block';
        inspector.classList.add('open');

        // Populate fields
        document.getElementById('input-label').value = button.config.label || '';
        document.getElementById('input-icon').value = button.config.icon || '';
        document.getElementById('input-color').value = button.config.color || '#1a1a2e';
        document.getElementById('input-color-text').value = button.config.color || '#1a1a2e';

        const actionType = button.config.action?.type || '';
        document.getElementById('select-action-type').value = actionType;
        this.updateActionConfig(actionType, button.config.action);
        this.populateSpanControls(button);
        this.updateButtonPreview();

        // Highlight selected button
        this.deck.getAllButtons().forEach(btn => {
            btn.element.classList.remove('selected');
        });
        button.element.classList.add('selected');
    }

    populateSpanControls(button = this.selectedButton) {
        if (!button) return;
        const colSelect = document.getElementById('input-col-span');
        const rowSelect = document.getElementById('input-row-span');
        if (!colSelect || !rowSelect) return;
        const cols = this.deck.config.cols || 4;
        const rows = this.deck.config.rows || 3;
        const maxCols = Math.max(1, cols - (button.col || 0));
        const maxRows = Math.max(1, rows - (button.row || 0));
        const currentCols = Math.max(1, Math.min(maxCols, button.config.colSpan || 1));
        const currentRows = Math.max(1, Math.min(maxRows, button.config.rowSpan || 1));
        const options = (max) => Array.from({ length: max }, (_, i) => {
            const value = i + 1;
            return `<option value="${value}">${value} cell${value === 1 ? '' : 's'}</option>`;
        }).join('');
        colSelect.innerHTML = options(maxCols);
        rowSelect.innerHTML = options(maxRows);
        colSelect.value = String(currentCols);
        rowSelect.value = String(currentRows);
        colSelect.disabled = maxCols <= 1;
        rowSelect.disabled = maxRows <= 1;
        const splitBtn = document.getElementById('btn-split-button');
        if (splitBtn) {
            splitBtn.disabled = (currentCols === 1 && currentRows === 1);
        }
        this.updateSpanHint();
    }

    updateSpanHint() {
        const hint = document.getElementById('span-hint');
        if (!hint || !this.selectedButton) return;
        const cols = parseInt(document.getElementById('input-col-span')?.value, 10) || 1;
        const rows = parseInt(document.getElementById('input-row-span')?.value, 10) || 1;
        const splitBtn = document.getElementById('btn-split-button');
        if (splitBtn) splitBtn.disabled = (cols === 1 && rows === 1);
        const currentCols = this.selectedButton.config.colSpan || 1;
        const currentRows = this.selectedButton.config.rowSpan || 1;
        if (cols === currentCols && rows === currentRows) {
            hint.textContent = (cols > 1 || rows > 1)
                ? `Merged ${cols}×${rows} (${cols * rows} cells)`
                : 'Single grid cell';
            return;
        }
        let clearCount = 0;
        try {
            const spans = this.getGridSpans();
            if (spans) {
                const configs = this.deck.getAllButtons().map((btn) => ({ ...btn.config }));
                const plan = spans.planMerge(
                    configs, this.deck.config.rows, this.deck.config.cols,
                    this.selectedButton.index, cols, rows
                );
                clearCount = plan.clearedContentIndices.length;
            }
        } catch (error) { /* hint only */ }
        if (clearCount > 0) {
            hint.textContent = `${cols}×${rows} — merging will clear ${clearCount} adjacent button${clearCount === 1 ? '' : 's'} with content`;
        } else {
            hint.textContent = `${cols}×${rows} — fills ${cols * rows} cell${cols * rows === 1 ? '' : 's'}`;
        }
    }

    getGridSpans() {
        return StudioGridSpansLib
            || (typeof GridSpans !== 'undefined' ? GridSpans : null);
    }

    applySelectedButtonSize(colSpan, rowSpan) {
        if (!this.selectedButton || !this.deck?.setButtonSize) return false;
        const spans = this.getGridSpans();
        if (!spans) return false;
        const index = this.selectedButton.index;
        const configs = this.deck.getAllButtons().map((btn) => ({ ...btn.config }));
        const plan = spans.planMerge(
            configs, this.deck.config.rows, this.deck.config.cols,
            index, colSpan, rowSpan
        );
        if (plan.colSpan === (this.selectedButton.config.colSpan || 1)
            && plan.rowSpan === (this.selectedButton.config.rowSpan || 1)) {
            return true;
        }
        const clearedCount = plan.clearedContentIndices.length;
        if (clearedCount > 0) {
            const ok = confirm(
                `Merge this button to ${plan.colSpan}×${plan.rowSpan}? ` +
                `This will clear ${clearedCount} adjacent button${clearedCount === 1 ? '' : 's'} with content ` +
                `(cell${clearedCount === 1 ? '' : 's'} ${plan.clearedContentIndices.map(i => i + 1).join(', ')}).`
            );
            if (!ok) {
                this.populateSpanControls(this.selectedButton);
                return false;
            }
        }
        const applied = this.deck.setButtonSize(index, plan.colSpan, plan.rowSpan);
        if (!applied) return false;
        applied.clearedIndices.forEach((clearedIndex) => {
            if (this.liveKeys?.unregisterWidget) this.liveKeys.unregisterWidget(clearedIndex);
            if (this.deck.setButtonState) this.deck.setButtonState(this.deck.buttons[clearedIndex], 'idle');
        });
        this.populateSpanControls(this.selectedButton);
        this.updateButtonPreview();
        if (this.profiles) this.profiles.saveCurrentProfile();
        this.showToast(applied.colSpan === 1 && applied.rowSpan === 1
            ? 'Button split back to 1×1'
            : `Button merged to ${applied.colSpan}×${applied.rowSpan}`);
        return true;
    }

    splitSelectedButton() {
        if (!this.selectedButton) return;
        this.applySelectedButtonSize(1, 1);
    }

    closeInspector() {
        this.selectedButton = null;
        const inspector = document.getElementById('inspector-panel');
        inspector.classList.remove('open');

        this.deck.getAllButtons().forEach(btn => {
            btn.element.classList.remove('selected');
        });
    }

    attrValue(value) {
        return this.escapeHtml(value ?? '');
    }

    suggestLabelIcon(action) {
        // Pure helper: guess button label + icon from an action config.
        if (!action || !action.type) return { label: '', icon: '' };
        const appIcons = {
            obs: '🎥', chrome: '🌐', edge: '🌐', firefox: '🦊',
            code: '💻', vscode: '💻', powershell: '💻', cmd: '💻',
            vlc: '🎥', discord: '💬', whatsapp: '💬', telegram: '✈️',
            notepad: '📝', excel: '📊', word: '📄', winword: '📄',
            teams: '👥', zoom: '📹', calc: '🔢', calculator: '🔢',
            terminal: '⚡', wt: '⚡', spotify: '🎵', steam: '🎮',
        };
        const appIconFor = (name) => {
            const key = String(name || '').toLowerCase().replace(/[^a-z0-9]/g, '');
            if (appIcons[key]) return appIcons[key];
            const hit = Object.keys(appIcons).find((k) => key.includes(k));
            return hit ? appIcons[hit] : '📂';
        };
        const titleCase = (text) => String(text || '')
            .replace(/[-_]+/g, ' ')
            .replace(/\b\w/g, (c) => c.toUpperCase())
            .trim();
        switch (action.type) {
            case 'open_app': {
                const raw = String(action.app || '').trim();
                const base = raw.split(/[\\/]/).pop().replace(/\.exe$/i, '') || raw;
                return { label: titleCase(base) || 'Open App', icon: appIconFor(base) };
            }
            case 'open_url':
            case 'http_check': {
                let host = 'Open Link';
                try {
                    host = new URL(action.url).hostname.replace(/^www\./, '') || host;
                } catch (error) { /* keep default */ }
                return { label: host, icon: '🌐' };
            }
            case 'switch_profile':
                return action.name
                    ? { label: action.name, icon: '🔄' }
                    : { label: 'Switch Profile', icon: '🔄' };
            case 'run_command': {
                const first = String(action.command || '').trim().split(/\s+/)[0] || 'Run';
                return { label: first.length > 14 ? `${first.slice(0, 14)}…` : first, icon: '⌨️' };
            }
            case 'keyboard_shortcut':
                return { label: action.keys || 'Shortcut', icon: '⌨️' };
            case 'home_assistant': {
                const entity = String(action.entity_id || '').split('.')[1]
                    || action.entity_id || 'Home';
                return { label: titleCase(entity) || 'Home', icon: '🏠' };
            }
            case 'obs_control': {
                const ops = {
                    set_scene: { label: action.scene || 'Scene', icon: '🎬' },
                    start_recording: { label: 'Start Rec', icon: '⏺️' },
                    stop_recording: { label: 'Stop Rec', icon: '⏹️' },
                    toggle_recording: { label: 'Rec Toggle', icon: '⏯️' },
                    set_source_visibility: { label: action.source || 'Source', icon: '📷' },
                };
                return ops[action.operation] || { label: 'OBS', icon: '🎥' };
            }
            case 'copy_text': {
                const text = String(action.text || '').trim() || 'Copy';
                return { label: text.length > 14 ? `${text.slice(0, 14)}…` : text, icon: '📋' };
            }
            case 'ping':
                return { label: action.host || 'Ping', icon: '📡' };
            case 'docker_command':
                return { label: action.dockerAction || 'Docker', icon: '🐳' };
            case 'macro':
                return { label: 'Macro', icon: '⚙️' };
            case 'audio_volume': {
                const names = {
                    volume_up: 'Volume +', volume_down: 'Volume −',
                    toggle_mute: 'Mute Toggle', mute: 'Mute', unmute: 'Unmute',
                    set: `Volume ${action.level ?? 50}%`
                };
                const icons = {
                    volume_up: '🔊', volume_down: '🔉',
                    toggle_mute: '🔇', mute: '🔇', unmute: '🔊', set: '🔊'
                };
                const op = String(action.operation || 'volume_up').toLowerCase();
                return { label: names[op] || 'Audio Volume', icon: icons[op] || '🔊' };
            }
            case 'audio_output': {
                const op = String(action.operation || 'next').toLowerCase();
                const names = { next: 'Next Output', previous: 'Previous Output', prev: 'Previous Output' };
                if (op === 'set') {
                    const device = String(action.device_name || action.device_id || '').trim();
                    const label = device
                        ? `Audio: ${device.length > 16 ? `${device.slice(0, 16)}…` : device}`
                        : 'Audio Output';
                    return { label, icon: '🎧' };
                }
                return { label: names[op] || 'Audio Output', icon: '🎧' };
            }
            case 'calendar':
                return { label: 'Calendar', icon: '📅' };
            case 'spotify': {
                const names = { toggle: 'Spotify', now: 'Now Playing', play: 'Play',
                    pause: 'Pause', next: 'Next', previous: 'Previous' };
                return { label: names[action.operation] || 'Spotify', icon: '🎵' };
            }
            case 'music':
                return { label: 'Music', icon: '🎵' };
            case 'ws2812': {
                const ledNames = { off: 'LED Off', solid: 'LED Solid', rainbow: 'Rainbow',
                    breathe: 'LED Breathe', chase: 'LED Chase',
                    twinkle: 'LED Twinkle', confetti: 'LED Confetti',
                    comet: 'LED Comet', marquee: 'LED Marquee',
                    fire: 'LED Fire', gradient: 'LED Gradient',
                    test: 'LED Test Walk', pixel: 'LED Pixel ' + (action.index ?? 0),
                    preset: 'LED Preset' + (action.preset ? ': ' + action.preset : '') };
                return { label: ledNames[action.mode] || 'LED', icon: '🌈' };
            }
            default:
                return { label: titleCase(action.type) || 'Action', icon: '⚙️' };
        }
    }

    autoFillLabelIcon(overwrite = false) {
        const actionType = document.getElementById('select-action-type')?.value || '';
        if (!actionType) return false;
        let action = null;
        try {
            action = this.buildActionFromInputs(actionType);
        } catch (error) {
            this.showToast(error.message, 3000);
            return false;
        }
        const suggestion = this.suggestLabelIcon(action);
        const labelInput = document.getElementById('input-label');
        const iconInput = document.getElementById('input-icon');
        let filled = false;
        if (labelInput && (overwrite || !labelInput.value.trim()) && suggestion.label) {
            labelInput.value = suggestion.label;
            filled = true;
        }
        if (iconInput && (overwrite || !iconInput.value.trim()) && suggestion.icon) {
            iconInput.value = suggestion.icon;
            filled = true;
        }
        if (filled) this.updateButtonPreview();
        return filled;
    }

    profileOptions(selectedName = '') {
        const names = (this.profiles?.profiles || []).map((p) => p.name).filter(Boolean);
        const unique = [...new Set(names)];
        return unique.map((name) => {
            const selected = name === selectedName ? ' selected' : '';
            return `<option value="${this.escapeHtml(name)}"${selected}>${this.escapeHtml(name)}</option>`;
        }).join('');
    }

    updateActionConfig(actionType, existingAction = null) {
        const configContainer = document.getElementById('action-config');
        configContainer.innerHTML = '';

        const configs = {
            'open_url': `
                <div class="form-group">
                    <label>URL</label>
                    <input type="text" id="action-url" class="form-control" placeholder="https://example.com" value="${this.attrValue(existingAction?.url)}">
                </div>
                <div class="form-group">
                    <label>Browser</label>
                    <select id="action-browser" class="form-control">
                        <option value="">System default</option>
                    </select>
                    <small id="action-browser-hint" style="opacity: 0.7;">Choose which browser opens the URL. Leave on System default to use your PC's default browser.</small>
                </div>
            `,
            'open_app': `
                <div class="form-group">
                    <label>Application</label>
                    <input type="text" id="action-app" class="form-control" placeholder="code, chrome.exe, notepad" value="${this.attrValue(existingAction?.app)}">
                </div>
                <div class="form-group">
                    <label>Installed on this PC (pick to fill)</label>
                    <select id="action-app-picker" class="form-control">
                        <option value="">Loading installed apps…</option>
                    </select>
                </div>
            `,
            'run_command': `
                <div class="form-group">
                    <label>Command</label>
                    <textarea id="action-command" class="form-control" rows="3" placeholder="dir">${this.escapeHtml(existingAction?.command || '')}</textarea>
                </div>
                <div class="form-group">
                    <label>Shell</label>
                    <select id="action-shell" class="form-control">
                        <option value="powershell" ${existingAction?.shell === 'powershell' ? 'selected' : ''}>PowerShell</option>
                        <option value="cmd" ${existingAction?.shell === 'cmd' ? 'selected' : ''}>CMD</option>
                    </select>
                </div>
            `,
            'obs_control': `
                <div class="form-group">
                    <label>OBS Operation</label>
                    <select id="action-obs-operation" class="form-control">
                        <option value="set_scene">Change Scene</option>
                        <option value="start_recording">Start Recording</option>
                        <option value="stop_recording">Stop Recording</option>
                        <option value="toggle_recording">Start/Stop Recording (Toggle)</option>
                        <option value="set_source_visibility">Show/Hide Source</option>
                    </select>
                </div>
                <div class="form-group" id="obs-scene-group">
                    <label>Scene Name</label>
                    <input type="text" id="action-obs-scene" class="form-control" placeholder="e.g. Gaming Scene" value="${this.attrValue(existingAction?.scene)}">
                </div>
                <div class="form-group" id="obs-source-group">
                    <label>Source Name</label>
                    <input type="text" id="action-obs-source" class="form-control" placeholder="e.g. Camera" value="${this.attrValue(existingAction?.source)}">
                </div>
                <div class="form-group" id="obs-visible-group">
                    <label>Visibility</label>
                    <select id="action-obs-visible" class="form-control">
                        <option value="true" ${existingAction?.visible !== false ? 'selected' : ''}>Show</option>
                        <option value="false" ${existingAction?.visible === false ? 'selected' : ''}>Hide</option>
                    </select>
                </div>
                <div class="form-group">
                    <label>OBS WebSocket Connection (optional)</label>
                    <input type="text" id="action-obs-host" class="form-control" placeholder="Host (default: 127.0.0.1)" value="${this.attrValue(existingAction?.host)}" style="margin-bottom: 6px;">
                    <input type="text" id="action-obs-port" class="form-control" placeholder="Port (default: 4455)" value="${this.attrValue(existingAction?.port)}" style="margin-bottom: 6px;">
                    <input type="password" id="action-obs-password" class="form-control" placeholder="Password (if set in OBS)" value="${this.attrValue(existingAction?.password)}">
                </div>
                <div class="form-group">
                    <button id="btn-obs-test" class="btn btn-secondary" type="button" style="width: 100%;">🔌 Test OBS Connection</button>
                    <div id="obs-test-result" style="margin-top: 6px; font-size: 12px; line-height: 1.4;"></div>
                    <small style="display: block; margin-top: 6px; opacity: 0.7;">Enable in OBS: Tools → WebSocket Server Settings (port 4455)</small>
                </div>
            `,
            'copy_text': `
                <div class="form-group">
                    <label>Text to Copy</label>
                    <textarea id="action-text" class="form-control" rows="3" placeholder="Text to copy...">${this.escapeHtml(existingAction?.text || '')}</textarea>
                </div>
            `,
            'ws2812': `
                <div class="form-group">
                    <label>LED Mode</label>
                    <select id="action-led-mode" class="form-control">
                        <option value="off" ${existingAction?.mode === 'off' ? 'selected' : ''}>Off</option>
                        <option value="solid" ${existingAction?.mode === 'solid' ? 'selected' : ''}>Solid Color</option>
                        <option value="rainbow" ${existingAction?.mode === 'rainbow' ? 'selected' : ''}>Rainbow</option>
                        <option value="breathe" ${existingAction?.mode === 'breathe' ? 'selected' : ''}>Breathe</option>
                        <option value="chase" ${existingAction?.mode === 'chase' ? 'selected' : ''}>Chase</option>
                        <option value="twinkle" ${existingAction?.mode === 'twinkle' ? 'selected' : ''}>Twinkle (sparkles)</option>
                        <option value="confetti" ${existingAction?.mode === 'confetti' ? 'selected' : ''}>Confetti</option>
                        <option value="comet" ${existingAction?.mode === 'comet' ? 'selected' : ''}>Comet</option>
                        <option value="marquee" ${existingAction?.mode === 'marquee' ? 'selected' : ''}>Marquee banner</option>
                        <option value="fire" ${existingAction?.mode === 'fire' ? 'selected' : ''}>Fire</option>
                        <option value="gradient" ${existingAction?.mode === 'gradient' ? 'selected' : ''}>Flowing gradient</option>
                        <option value="test" ${existingAction?.mode === 'test' ? 'selected' : ''}>Test (walk all pixels)</option>
                        <option value="pixel" ${existingAction?.mode === 'pixel' ? 'selected' : ''}>Single Pixel</option>
                        <option value="preset" ${existingAction?.mode === 'preset' ? 'selected' : ''}>Preset (WLED-style)</option>
                    </select>
                </div>
                <div class="form-group" id="led-preset-group" style="display: ${existingAction?.mode === 'preset' ? 'block' : 'none'};">
                    <label>Preset (saved on the server, synced to the device)</label>
                    <div style="display: flex; gap: 6px;">
                        <select id="action-led-preset" class="form-control">
                            <option value="">Loading presets…</option>
                        </select>
                        <button id="btn-led-preset-save" class="btn btn-secondary" type="button" title="Save current settings below as a new preset">💾</button>
                        <button id="btn-led-preset-del" class="btn btn-secondary" type="button" title="Delete the selected preset">🗑</button>
                    </div>
                    <small style="opacity: 0.7;">For 💾 choose mode/color/brightness first, then save it under a name — buttons can then switch instantly.</small>
                </div>
                <div class="form-group">
                    <label>Pixel Index (0–63, single-pixel mode)</label>
                    <input type="number" id="action-led-index" class="form-control" min="0" max="63"
                        value="${existingAction?.index ?? 0}">
                    <small style="opacity: 0.7;">Linear LED number as wired: 0 = first pixel at the connector, +1 each pixel (rows on an 8x8 panel: index % 8 = row position).</small>
                </div>
                <div class="form-group">
                    <label>Color (solid/breathe/chase)</label>
                    <div class="color-picker-group">
                        <input type="color" id="action-led-color" class="color-input" value="${this.attrValue(existingAction?.color || '#008080')}">
                        <input type="text" id="action-led-color-text" class="form-control color-text" value="${this.attrValue(existingAction?.color || '#008080')}">
                    </div>
                </div>
                <div class="form-group">
                    <label>Brightness (0–80, USB power limit)</label>
                    <input type="number" id="action-led-brightness" class="form-control" min="0" max="80" value="${existingAction?.brightness ?? 40}">
                </div>
                <small style="display: block; margin-top: 6px; opacity: 0.7;">Runs locally on the ESP32 (WS2812B data on GPIO 22, CN1 connector). Mode is saved on the device and restored at boot.</small>
            `,
            'keyboard_shortcut': `
                <div class="form-group">
                    <label>Keys (e.g. ctrl+c, win+l, media_play_pause)</label>
                    <div style="display: flex; gap: 6px;">
                        <input type="text" id="action-keys" class="form-control" placeholder="ctrl+shift+s" value="${this.attrValue(existingAction?.keys)}">
                        <button id="btn-capture-keys" class="btn btn-secondary" type="button" title="Press the keys instead of typing">🎹</button>
                    </div>
                </div>
                <small style="display: block; margin-top: 6px; opacity: 0.7;">Modifiers: ctrl, alt, shift, win + key (a-z, 0-9, f1-f24, enter, tab, esc, arrows, media_play_pause, volume_up...). Ctrl+Alt+Delete is blocked by Windows.</small>
            `,
            'audio_volume': `
                <div class="form-group">
                    <label>Volume Operation</label>
                    <select id="action-audio-volume-op" class="form-control">
                        <option value="volume_up">Volume Up (+)</option>
                        <option value="volume_down">Volume Down (−)</option>
                        <option value="toggle_mute">Mute / Unmute (toggle)</option>
                        <option value="mute">Mute</option>
                        <option value="unmute">Unmute</option>
                        <option value="set">Set exact level</option>
                    </select>
                </div>
                <div class="form-group" id="audio-volume-step-group">
                    <label>Step size (%)</label>
                    <input type="number" id="action-audio-step" class="form-control" min="1" max="50" value="${existingAction?.step ?? 10}">
                    <small style="opacity: 0.7;">How much to raise/lower on each press.</small>
                </div>
                <div class="form-group" id="audio-volume-level-group" style="display: none;">
                    <label>Volume level (%)</label>
                    <input type="number" id="action-audio-level" class="form-control" min="0" max="100" value="${existingAction?.level ?? 50}">
                </div>
                <small style="display: block; margin-top: 6px; opacity: 0.7;">Controls the PC master volume (Windows Core Audio, or Linux PulseAudio/PipeWire/ALSA). The phone/PC audio output changes — the ESP32 only triggers the action.</small>
            `,
            'audio_output': `
                <div class="form-group">
                    <label>Output Operation</label>
                    <select id="action-audio-output-op" class="form-control">
                        <option value="next">Next output device (cycle)</option>
                        <option value="previous">Previous output device</option>
                        <option value="set">Switch to a specific device</option>
                    </select>
                </div>
                <div class="form-group" id="audio-output-device-group" style="display: none;">
                    <label>Output device</label>
                    <select id="action-audio-device" class="form-control">
                        <option value="">Loading output devices…</option>
                    </select>
                    <small style="opacity: 0.7;">List comes from the companion PC. Refresh in ⚙ Settings → Audio if you plug in a new device.</small>
                </div>
            `,
            'home_assistant': `
                <div class="form-group" style="border: 1px solid var(--line); border-radius: 10px; padding: 10px;">
                    <label>HA Server</label>
                    <input type="text" id="action-ha-server-url" class="form-control" placeholder="http://192.168.1.50:8123" value="" style="margin-bottom: 6px;">
                    <input type="password" id="action-ha-server-token" class="form-control" placeholder="Long-lived token (saved on server only)" value="" style="margin-bottom: 6px;">
                    <button id="btn-ha-save-server" class="btn btn-secondary" type="button" style="width: 100%;">💾 Save server settings</button>
                    <div id="ha-server-result" style="margin-top: 6px; font-size: 12px; line-height: 1.4;"></div>
                </div>
                <div class="form-group">
                    <label>Devices (pick to fill Entity ID)</label>
                    <div style="display: flex; gap: 6px;">
                        <button id="btn-ha-load-devices" class="btn btn-secondary" type="button" style="flex: 1;">🔄 Load devices</button>
                    </div>
                    <select id="action-ha-entity-select" class="form-control" style="margin-top: 6px;">
                        <option value="">— load devices first —</option>
                    </select>
                </div>
                <div class="form-group">
                    <label>Domain</label>
                    <select id="action-ha-domain" class="form-control">
                        <option value="light" ${existingAction?.domain === 'light' ? 'selected' : ''}>Light</option>
                        <option value="switch" ${existingAction?.domain === 'switch' ? 'selected' : ''}>Switch</option>
                        <option value="script" ${existingAction?.domain === 'script' ? 'selected' : ''}>Script</option>
                        <option value="scene" ${existingAction?.domain === 'scene' ? 'selected' : ''}>Scene</option>
                        <option value="fan" ${existingAction?.domain === 'fan' ? 'selected' : ''}>Fan</option>
                        <option value="cover" ${existingAction?.domain === 'cover' ? 'selected' : ''}>Cover</option>
                        <option value="climate" ${existingAction?.domain === 'climate' ? 'selected' : ''}>Climate</option>
                        <option value="media_player" ${existingAction?.domain === 'media_player' ? 'selected' : ''}>Media Player</option>
                        <option value="automation" ${existingAction?.domain === 'automation' ? 'selected' : ''}>Automation</option>
                        <option value="input_boolean" ${existingAction?.domain === 'input_boolean' ? 'selected' : ''}>Input Boolean</option>
                        <option value="lock" ${existingAction?.domain === 'lock' ? 'selected' : ''}>Lock</option>
                        <option value="vacuum" ${existingAction?.domain === 'vacuum' ? 'selected' : ''}>Vacuum</option>
                        <option value="homeassistant" ${existingAction?.domain === 'homeassistant' ? 'selected' : ''}>Home Assistant</option>
                    </select>
                </div>
                <div class="form-group">
                    <label>Service</label>
                    <input type="text" id="action-ha-service" class="form-control" placeholder="turn_on" value="${this.attrValue(existingAction?.service)}">
                </div>
                <div class="form-group">
                    <label>Entity ID</label>
                    <input type="text" id="action-ha-entity" class="form-control" placeholder="light.bedroom" value="${this.attrValue(existingAction?.entity_id)}">
                </div>
                <div class="form-group">
                    <label>Service Data (JSON, optional)</label>
                    <input type="text" id="action-ha-data" class="form-control" placeholder='{"brightness": 128}' value="${this.attrValue(existingAction?.data)}">
                </div>
                <div class="form-group">
                    <label>HA URL override (optional)</label>
                    <input type="text" id="action-ha-url" class="form-control" placeholder="Default from server env" value="${this.attrValue(existingAction?.url)}">
                </div>
                <div class="form-group">
                    <button id="btn-ha-test" class="btn btn-secondary" type="button" style="width: 100%;">🔌 Test HA Connection</button>
                    <div id="ha-test-result" style="margin-top: 6px; font-size: 12px; line-height: 1.4;"></div>
                    <small style="display: block; margin-top: 6px; opacity: 0.7;">Set HA_URL and HA_TOKEN on the server PC (HA → profile → Security → Long-lived access tokens). The token is never stored in profiles.</small>
                </div>
            `,
            'http_check': `
                <div class="form-group">
                    <label>URL to Check</label>
                    <input type="text" id="action-url" class="form-control" placeholder="http://localhost:3000" value="${this.attrValue(existingAction?.url)}">
                </div>
            `,
            'ping': `
                <div class="form-group">
                    <label>Host</label>
                    <input type="text" id="action-host" class="form-control" placeholder="8.8.8.8 or google.com" value="${this.attrValue(existingAction?.host || '8.8.8.8')}">
                </div>
            `,
            'docker_command': `
                <div class="form-group">
                    <label>Action</label>
                    <select id="action-docker-action" class="form-control">
                        <option value="start" ${existingAction?.dockerAction === 'start' ? 'selected' : ''}>Start</option>
                        <option value="stop" ${existingAction?.dockerAction === 'stop' ? 'selected' : ''}>Stop</option>
                        <option value="restart" ${existingAction?.dockerAction === 'restart' ? 'selected' : ''}>Restart</option>
                        <option value="status" ${existingAction?.dockerAction === 'status' ? 'selected' : ''}>Status</option>
                    </select>
                </div>
                <div class="form-group">
                    <label>Container Name</label>
                    <input type="text" id="action-container" class="form-control" placeholder="container-name" value="${this.attrValue(existingAction?.container)}">
                </div>
            `,
            'widget': `
                <div class="form-group">
                    <label>Widget Type</label>
                    <select id="action-widget-type" class="form-control">
                        <option value="clock">Clock</option>
                        <option value="date">Date</option>
                        <option value="cpu_ram">CPU & RAM Monitor</option>
                        <option value="stopwatch">Stopwatch</option>
                        <option value="timer">Timer</option>
                        <option value="pomodoro">Pomodoro</option>
                        <option value="ping_monitor">Ping Monitor</option>
                        <option value="uptime">Uptime</option>
                    </select>
                </div>
                <div id="pomodoro-config" style="display: none; margin-top: 8px;">
                    <div class="form-group">
                        <label>Task name</label>
                        <input type="text" id="action-pomo-task" class="form-control" maxlength="24" placeholder="Deep Work">
                    </div>
                    <div class="form-group">
                        <label>Focus (minutes)</label>
                        <input type="number" id="action-pomo-work" class="form-control" min="1" max="180" value="25">
                    </div>
                    <div class="form-group">
                        <label>Short break (minutes)</label>
                        <input type="number" id="action-pomo-short" class="form-control" min="1" max="60" value="5">
                    </div>
                    <div class="form-group">
                        <label>Long break (minutes)</label>
                        <input type="number" id="action-pomo-long" class="form-control" min="1" max="90" value="15">
                    </div>
                    <div class="form-group">
                        <label>Sessions before long break</label>
                        <input type="number" id="action-pomo-sessions" class="form-control" min="1" max="12" value="4">
                    </div>
                    <div class="form-group">
                        <label><input type="checkbox" id="action-pomo-autostart"> Auto-start next phase</label>
                    </div>
                    <small style="display: block; margin-top: 6px; opacity: 0.7;">Press = start/pause · double-press = reset session</small>
                </div>
                <div id="timer-config" style="display: none; margin-top: 8px;">
                    <div class="form-group">
                        <label>Duration (mm:ss)</label>
                        <input type="text" id="action-timer-duration" class="form-control" maxlength="5" placeholder="05:00">
                    </div>
                    <small style="display: block; margin-top: 6px; opacity: 0.7;">Press = start/pause · press at 00:00 = reset</small>
                </div>
            `,
            'switch_profile': `
                <div class="form-group">
                    <label>Target Profile</label>
                    <select id="action-profile-name" class="form-control">
                        <option value="">🔄 Cycle through all profiles</option>
                        ${this.profileOptions(existingAction?.name)}
                    </select>
                </div>
                <p class="text-muted" style="font-size: 12px; color: #888;">Pick a profile to jump to, or cycle through all.</p>
            `,
            'calendar': `
                <div class="form-group">
                    <label>Google Calendar</label>
                    <p class="text-muted" style="font-size: 12px; color: #888;">Tap shows upcoming events on the ESP32 screen. Connect once in ⚙ Settings → Integrations.</p>
                </div>
            `,
            'music': `
                <div class="form-group">
                    <label>SD Music Player</label>
                    <p class="text-muted" style="font-size: 12px; color: #888;">Tap opens the on-device player for .mp3 files in the SD card /mp3 folder. Fully offline.</p>
                </div>
            `,
            'spotify': `
                <div class="form-group">
                    <label>Operation</label>
                    <select id="action-spotify-operation" class="form-control">
                        <option value="toggle">Play / Pause (toggle)</option>
                        <option value="now">Show now playing</option>
                        <option value="play">Play</option>
                        <option value="pause">Pause</option>
                        <option value="next">Next track</option>
                        <option value="previous">Previous track</option>
                    </select>
                </div>
                <p class="text-muted" style="font-size: 12px; color: #888;">Controls Spotify on your phone/PC (Premium + open app needed). Connect once in ⚙ Settings → Integrations.</p>
            `,
            'macro': `
                <div class="form-group">
                    <label>Steps (run in order)</label>
                    <div id="macro-steps-list"></div>
                    <button id="btn-macro-add-step" class="btn btn-secondary" type="button" style="width: 100%; margin-top: 6px;">+ Add step</button>
                </div>
                <small style="display: block; margin-top: 6px; opacity: 0.7;">Each step: type + value (keys / app / url / command / text / ms for delay) + optional pause after it.</small>
            `
        };

        if (configs[actionType]) {
            configContainer.innerHTML = configs[actionType];
        }

        if (actionType === 'widget') {
            this.setupWidgetConfig();
        }

        if (actionType === 'macro') {
            this.setupMacroConfig(existingAction);
        }

        if (actionType === 'home_assistant') {
            this.setupHaConfig(existingAction);
        }

        if (actionType === 'obs_control') {
            this.setupObsConfig(existingAction);
        }

        if (actionType === 'open_app') {
            this.setupOpenAppPicker();
        }

        if (actionType === 'open_url') {
            this.setupBrowserPicker(existingAction);
        }

        if (actionType === 'switch_profile') {
            this.setupProfilePicker();
        }

        if (actionType === 'keyboard_shortcut') {
            this.setupKeysCapture();
        }

        if (actionType === 'spotify') {
            this.setupSpotifyConfig(existingAction);
        }

        if (actionType === 'audio_volume') {
            this.setupAudioVolumeConfig(existingAction);
        }

        if (actionType === 'audio_output') {
            this.setupAudioOutputConfig(existingAction);
        }

        if (actionType === 'ws2812') {
            this.setupWs2812Config(existingAction);
        }
    }

    // WLED-style LED presets: list/save/delete via the server, referenced
    // by name inside the button action (device syncs the list each cycle).
    setupWs2812Config(existingAction = null) {
        const modeSel = document.getElementById('action-led-mode');
        const presetGroup = document.getElementById('led-preset-group');
        modeSel?.addEventListener('change', () => {
            if (presetGroup) {
                presetGroup.style.display = modeSel.value === 'preset' ? 'block' : 'none';
            }
        });
        this.refreshLedPresets(existingAction?.preset || '');
        document.getElementById('btn-led-preset-save')?.addEventListener('click', () => this.ledPresetAction('save'));
        document.getElementById('btn-led-preset-del')?.addEventListener('click', () => this.ledPresetAction('delete'));
    }

    async refreshLedPresets(selected = '') {
        const sel = document.getElementById('action-led-preset');
        if (!sel) return;
        try {
            const response = await fetch(`${this.actions.serverUrl}/api/led-presets`);
            if (!response.ok) throw new Error(`load failed (${response.status})`);
            const data = await response.json();
            const presets = Array.isArray(data.presets) ? data.presets : [];
            sel.innerHTML = presets.length
                ? presets.map((p) =>
                    `<option value="${this.escapeHtml(p.name)}"${p.name === selected ? ' selected' : ''}>${this.escapeHtml(p.name)}</option>`)
                    .join('')
                : '<option value="">No presets yet — 💾 save one</option>';
        } catch (error) {
            sel.innerHTML = '<option value="">Presets unavailable (server offline?)</option>';
        }
    }

    async ledPresetAction(operation) {
        const sel = document.getElementById('action-led-preset');
        const name = (operation === 'save')
            ? (prompt('Preset name (e.g. cinema, gaming, chill):') || '').trim()
            : (sel?.value || '').trim();
        if (!name) return;
        const body = (operation === 'save')
            ? {
                op: 'save',
                name,
                mode: document.getElementById('action-led-mode')?.value || 'solid',
                color: document.getElementById('action-led-color')?.value || '#008080',
                brightness: parseInt(document.getElementById('action-led-brightness')?.value, 10) || 40,
                index: parseInt(document.getElementById('action-led-index')?.value, 10) || 0
            }
            : { op: 'delete', name };
        try {
            const response = await fetch(`${this.actions.serverUrl}/api/led-presets`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(body)
            });
            const result = await response.json();
            if (!response.ok || !result.success) {
                throw new Error(result.error || 'failed');
            }
            const presetMode = document.getElementById('action-led-mode');
            if (operation === 'save' && presetMode) {
                presetMode.value = 'preset';
                document.getElementById('led-preset-group').style.display = 'block';
            }
            this.showToast(operation === 'save'
                ? `Preset saved: ${name}`
                : `Preset deleted: ${name}`, 2500);
            this.autoFillLabelIcon(false);
            await this.refreshLedPresets(operation === 'save' ? name : '');
        } catch (error) {
            this.showToast(`Preset ${operation}: ${error.message}`, 3000);
        }
    }

    setupSpotifyConfig(existingAction = null) {
        const select = document.getElementById('action-spotify-operation');
        if (select && existingAction?.operation) {
            select.value = existingAction.operation;
        }
    }

    setupAudioVolumeConfig(existingAction = null) {
        const select = document.getElementById('action-audio-volume-op');
        if (select) {
            const raw = String(existingAction?.operation || 'volume_up').toLowerCase();
            const aliases = {
                up: 'volume_up', increase: 'volume_up',
                down: 'volume_down', decrease: 'volume_down',
                toggle: 'toggle_mute', mute_toggle: 'toggle_mute', togglemute: 'toggle_mute'
            };
            const operation = aliases[raw] || raw;
            const allowed = ['volume_up', 'volume_down', 'toggle_mute', 'mute', 'unmute', 'set'];
            select.value = allowed.includes(operation) ? operation : 'volume_up';
        }
        this.updateAudioVolumeFields();
        select?.addEventListener('change', () => this.updateAudioVolumeFields());
    }

    updateAudioVolumeFields() {
        const operation = document.getElementById('action-audio-volume-op')?.value || 'volume_up';
        const stepGroup = document.getElementById('audio-volume-step-group');
        const levelGroup = document.getElementById('audio-volume-level-group');
        if (stepGroup) stepGroup.style.display = (operation === 'volume_up' || operation === 'volume_down') ? 'block' : 'none';
        if (levelGroup) levelGroup.style.display = operation === 'set' ? 'block' : 'none';
    }

    setupAudioOutputConfig(existingAction = null) {
        const opSelect = document.getElementById('action-audio-output-op');
        const deviceGroup = document.getElementById('audio-output-device-group');
        if (opSelect) {
            const raw = String(existingAction?.operation || 'next').toLowerCase();
            const aliases = { prev: 'previous', select: 'set' };
            const operation = aliases[raw] || raw;
            opSelect.value = ['next', 'previous', 'set'].includes(operation) ? operation : 'next';
        }
        const sync = () => {
            if (deviceGroup) deviceGroup.style.display = opSelect?.value === 'set' ? 'block' : 'none';
        };
        opSelect?.addEventListener('change', sync);
        sync();
        this.loadAudioActionDevices(existingAction);
    }

    async loadAudioActionDevices(existingAction = null) {
        const picker = document.getElementById('action-audio-device');
        if (!picker) return;
        const currentId = String(existingAction?.device_id || '');
        const fallbackName = String(existingAction?.device_name || currentId || 'Current output');
        let devices = [];
        try {
            const response = await fetch(`${this.actions.serverUrl}/api/audio/status`);
            const status = await response.json();
            if (response.ok && status.success && status.supported !== false) {
                devices = Array.isArray(status.devices) ? status.devices : [];
            }
        } catch (error) { /* show current/fallback */ }
        if (currentId && !devices.some((device) => String(device.id) === currentId)) {
            devices = [{ id: currentId, name: fallbackName }, ...devices];
        }
        if (!devices.length) {
            const fallback = fallbackName !== 'Current output' ? fallbackName : '';
            devices = fallback ? [{ id: fallback, name: fallback }] : [];
        }
        if (picker.isConnected === false) return;
        picker.innerHTML = devices.length
            ? devices.map((device) => {
                const id = this.escapeHtml(device.id || '');
                const name = this.escapeHtml(device.name || device.id || 'Audio output');
                return `<option value="${id}" data-name="${name}">${name}</option>`;
            }).join('')
            : '<option value="">No output devices available</option>';
        if (currentId) {
            picker.value = currentId;
        } else if (existingAction?.device_name) {
            const wanted = String(existingAction.device_name).toLowerCase();
            const match = devices.find((device) => String(device.name || '').toLowerCase() === wanted);
            if (match) picker.value = String(match.id);
        }
    }

    setupProfilePicker() {
        document.getElementById('action-profile-name')?.addEventListener('change', () => {
            this.autoFillLabelIcon(false);
        });
    }

    keyComboFromEvent(event) {
        // Pure helper: KeyboardEvent-like -> "ctrl+shift+s" (server vocabulary).
        // Returns { combo } when complete, { armed } while only modifiers are
        // held, or null when the key cannot be used (bare Esc cancels).
        const mods = [];
        if (event.ctrlKey) mods.push('ctrl');
        if (event.altKey) mods.push('alt');
        if (event.shiftKey) mods.push('shift');
        if (event.metaKey) mods.push('win');
        const key = event.key || '';
        if (['Control', 'Alt', 'Shift', 'Meta'].includes(key)) {
            return { armed: true, hint: mods.join('+') };
        }
        const named = {
            ' ': 'space', Enter: 'enter', Tab: 'tab', Escape: 'esc',
            Delete: 'delete', Insert: 'insert', Home: 'home', End: 'end',
            PageUp: 'pgup', PageDown: 'pgdn', CapsLock: 'capslock',
            PrintScreen: 'printscreen', Pause: 'pause',
            AudioVolumeMute: 'mute', AudioVolumeUp: 'volume_up',
            AudioVolumeDown: 'volume_down', MediaTrackNext: 'next_track',
            MediaTrackPrevious: 'prev_track', MediaPlayPause: 'play_pause',
            MediaStop: 'media_stop', LaunchMediaPlayer: 'play_pause',
        };
        let base = named[key];
        if (!base) {
            if (/^[a-z0-9]$/i.test(key)) {
                base = key.toLowerCase();
            } else if (/^Arrow(Up|Down|Left|Right)$/.test(key)) {
                base = key.slice(5).toLowerCase();
            } else if (/^F([1-9]|1[0-9]|2[0-4])$/.test(key)) {
                base = key.toLowerCase();
            } else {
                return null;
            }
        }
        if (base === 'esc' && mods.length === 0) return null; // bare Esc cancels
        return { combo: [...mods, base].join('+') };
    }

    captureKeyCombo(input, button) {
        if (!input || !button || button.dataset.armed === '1') return;
        button.dataset.armed = '1';
        const original = button.textContent;
        button.textContent = '…';
        button.title = 'Press the keys now (Esc cancels)';
        const done = () => {
            button.dataset.armed = '';
            button.textContent = original;
            button.title = 'Press the keys instead of typing';
            document.removeEventListener('keydown', onKey, true);
        };
        const onKey = (event) => {
            event.preventDefault();
            event.stopPropagation();
            const result = this.keyComboFromEvent(event);
            if (!result) {
                done(); // unmappable key or bare Esc: cancel
                return;
            }
            if (result.combo) {
                input.value = result.combo;
                input.dispatchEvent(new Event('input', { bubbles: true }));
                this.showToast(`Captured: ${result.combo}`);
                done();
            } else {
                button.textContent = result.hint ? `${result.hint}+…` : '…';
            }
        };
        document.addEventListener('keydown', onKey, true);
    }

    setupKeysCapture() {
        const input = document.getElementById('action-keys');
        const button = document.getElementById('btn-capture-keys');
        button?.addEventListener('click', () => this.captureKeyCombo(input, button));
    }

    async setupBrowserPicker(existingAction = null) {
        const picker = document.getElementById('action-browser');
        if (!picker) return;
        const current = String(existingAction?.browser || '').trim();
        const hint = document.getElementById('action-browser-hint');
        const buildOptions = (browsers) => {
            let html = '<option value="">System default</option>';
            for (const browser of browsers || []) {
                const id = String(browser.id || '').trim();
                if (!id) continue;
                const name = browser.name || id;
                html += `<option value="${this.escapeHtml(id)}">${this.escapeHtml(name)}</option>`;
            }
            if (current && !(browsers || []).some((browser) => String(browser.id || '').trim() === current)) {
                html += `<option value="${this.escapeHtml(current)}">${this.escapeHtml(current)}</option>`;
            }
            return html;
        };
        try {
            const response = await fetch(`${this.actions.serverUrl}/api/browsers`);
            const result = await response.json();
            if (!response.ok || !result.success) {
                throw new Error(result.error || 'Failed to list browsers');
            }
            const browsers = Array.isArray(result.browsers) ? result.browsers : [];
            picker.innerHTML = buildOptions(browsers);
            picker.value = current;
            if (!browsers.length && hint) {
                hint.textContent = 'No browsers detected automatically — System default will be used.';
            }
        } catch (error) {
            picker.innerHTML = buildOptions([]);
            picker.value = current;
            if (hint) {
                hint.textContent = 'Browser list unavailable — System default will be used.';
            }
        }
    }

    async setupOpenAppPicker() {
        const picker = document.getElementById('action-app-picker');
        const input = document.getElementById('action-app');
        if (!picker || !input) return;
        picker.innerHTML = '<option value="">Loading installed apps…</option>';
        try {
            const response = await fetch(`${this.actions.serverUrl}/api/installed-apps`);
            const result = await response.json();
            if (!result.success) {
                throw new Error(result.error || 'Failed to list installed apps');
            }
            picker.innerHTML = '<option value="">— pick an installed app —</option>';
            for (const app of result.apps || []) {
                const option = document.createElement('option');
                option.value = app.exe || app.name;
                option.textContent = app.exe ? `${app.name} (${app.exe})` : app.name;
                option.title = app.exe || app.name;
                picker.appendChild(option);
            }
        } catch (error) {
            picker.innerHTML = '<option value="">Installed list unavailable</option>';
        }
        picker.addEventListener('change', () => {
            if (picker.value) {
                input.value = picker.value;
                this.autoFillLabelIcon(false);
            }
        });
    }

    parseDurationMmSs(text, fallback) {
        const match = String(text || '').trim().match(/^(\d{1,3}):([0-5]?\d)$/);
        if (!match) return fallback;
        const total = parseInt(match[1], 10) * 60 + parseInt(match[2], 10);
        return total > 0 ? total : fallback;
    }

    formatDurationMmSs(totalSeconds) {
        const total = Math.max(0, Math.round(totalSeconds || 0));
        return `${Math.floor(total / 60).toString().padStart(2, '0')}:${(total % 60).toString().padStart(2, '0')}`;
    }

    setupWidgetConfig() {
        const typeSelect = document.getElementById('action-widget-type');
        const pomoConfig = document.getElementById('pomodoro-config');
        if (!typeSelect || !pomoConfig) return;
        const timerConfig = document.getElementById('timer-config');
        const syncPomoVisibility = () => {
            pomoConfig.style.display = typeSelect.value === 'pomodoro' ? 'block' : 'none';
            if (timerConfig) {
                timerConfig.style.display = typeSelect.value === 'timer' ? 'block' : 'none';
            }
        };
        typeSelect.addEventListener('change', syncPomoVisibility);
        syncPomoVisibility();
        // Prefill from the selected button's saved widget (if any).
        const saved = this.selectedButton?.config?.widget || {};
        if (saved.type) {
            typeSelect.value = saved.type;
            syncPomoVisibility();
        }
        const config = saved.config || {};
        const setVal = (id, value) => {
            const el = document.getElementById(id);
            if (el && value !== undefined && value !== null && value !== '') {
                el.value = value;
            }
        };
        setVal('action-pomo-task', config.task);
        setVal('action-pomo-work', config.workMinutes);
        setVal('action-pomo-short', config.shortBreakMinutes);
        setVal('action-pomo-long', config.longBreakMinutes);
        setVal('action-pomo-sessions', config.sessionsBeforeLong);
        const autoStart = document.getElementById('action-pomo-autostart');
        if (autoStart && config.autoStart === true) {
            autoStart.checked = true;
        }
        const timerDuration = document.getElementById('action-timer-duration');
        if (timerDuration && Number.isFinite(config.duration) && config.duration > 0) {
            timerDuration.value = this.formatDurationMmSs(config.duration);
        } else if (timerDuration && !timerDuration.value) {
            timerDuration.value = '05:00';
        }
    }

    buildWidgetConfig(widgetType) {
        // Merge over the saved config so fields the form doesn't show
        // (e.g. timer duration) are never wiped back to defaults.
        const saved = this.selectedButton?.config?.widget?.config;
        const base = (saved && typeof saved === 'object') ? { ...saved } : {};
        if (widgetType === 'pomodoro') {
            const num = (id, fallback) => {
                const v = parseFloat(document.getElementById(id)?.value);
                return Number.isFinite(v) && v > 0 ? v : fallback;
            };
            return {
                ...base,
                task: (document.getElementById('action-pomo-task')?.value || '').trim().slice(0, 24),
                workMinutes: num('action-pomo-work', 25),
                shortBreakMinutes: num('action-pomo-short', 5),
                longBreakMinutes: num('action-pomo-long', 15),
                sessionsBeforeLong: Math.max(1, Math.round(num('action-pomo-sessions', 4))),
                autoStart: document.getElementById('action-pomo-autostart')?.checked === true
            };
        }
        if (widgetType === 'timer') {
            const input = document.getElementById('action-timer-duration');
            const fallback = (Number.isFinite(base.duration) && base.duration > 0)
                ? base.duration : 300;
            return {
                ...base,
                duration: this.parseDurationMmSs(input?.value, fallback),
            };
        }
        return base;
    }

    setupMacroConfig(existingAction = null) {
        const list = document.getElementById('macro-steps-list');
        const addBtn = document.getElementById('btn-macro-add-step');
        if (!list || !addBtn) return;

        const steps = Array.isArray(existingAction?.steps) ? existingAction.steps : [];
        list.innerHTML = '';
        steps.forEach((step) => this.addMacroStepRow(list, step));
        if (steps.length === 0) {
            this.addMacroStepRow(list, {});
        }

        addBtn.addEventListener('click', () => this.addMacroStepRow(list, {}));
    }

    addMacroStepRow(list, step = {}) {
        const row = document.createElement('div');
        row.className = 'macro-step';
        const type = step.type || 'keyboard_shortcut';
        let stepValue = step.keys ?? step.app ?? step.url ?? step.command ?? step.text ?? step.ms
            ?? (step.entity_id ? step.domain + '.' + step.service + ':' + step.entity_id : '');
        if (type === 'audio_volume') {
            const op = String(step.operation || 'toggle_mute').toLowerCase();
            const alias = { up: 'volume_up', increase: 'volume_up', down: 'volume_down',
                decrease: 'volume_down', toggle: 'toggle_mute', mute_toggle: 'toggle_mute' };
            const normalized = alias[op] || op;
            if (normalized === 'volume_up' || normalized === 'volume_down') {
                stepValue = `${normalized === 'volume_up' ? 'up' : 'down'} ${step.step ?? 10}`;
            } else if (normalized === 'set') {
                stepValue = `set ${step.level ?? 50}`;
            } else {
                stepValue = normalized;
            }
        } else if (type === 'audio_output') {
            const op = String(step.operation || 'next').toLowerCase();
            stepValue = op === 'set' ? `set ${step.device_name || step.device_id || ''}`.trim() : op;
        }
        row.innerHTML = `
            <div class="macro-step-row1">
                <select class="macro-step-type form-control">
                    <option value="keyboard_shortcut" ${type === 'keyboard_shortcut' ? 'selected' : ''}>Keys</option>
                    <option value="open_app" ${type === 'open_app' ? 'selected' : ''}>Open app</option>
                    <option value="open_url" ${type === 'open_url' ? 'selected' : ''}>Open URL</option>
                    <option value="run_command" ${type === 'run_command' ? 'selected' : ''}>Command</option>
                    <option value="copy_text" ${type === 'copy_text' ? 'selected' : ''}>Copy text</option>
                    <option value="home_assistant" ${type === 'home_assistant' ? 'selected' : ''}>Home Asst</option>
                    <option value="audio_volume" ${type === 'audio_volume' ? 'selected' : ''}>Audio volume</option>
                    <option value="audio_output" ${type === 'audio_output' ? 'selected' : ''}>Audio output</option>
                    <option value="delay" ${type === 'delay' ? 'selected' : ''}>Wait</option>
                </select>
                <input class="macro-step-value form-control" placeholder="keys / app / url… (audio: up 10, set 50, next)" value="${this.attrValue(stepValue ?? '')}">
                <button class="macro-step-capture btn btn-secondary" type="button" title="Press the keys instead of typing">🎹</button>
            </div>
            <div class="macro-step-row2">
                <input class="macro-step-delay form-control" type="number" min="0" max="10000" placeholder="pause ms" value="${this.attrValue(step.delay ?? '')}">
                <span class="macro-step-hint">pause after step</span>
                <button class="macro-step-remove btn btn-secondary" type="button">✕</button>
            </div>
        `;
        row.querySelector('.macro-step-remove').addEventListener('click', () => row.remove());
        row.querySelector('.macro-step-capture').addEventListener('click', (e) => {
            this.captureKeyCombo(
                row.querySelector('.macro-step-value'),
                e.currentTarget
            );
        });
        list.appendChild(row);
    }

    setupObsConfig(existingAction = null) {
        const operationSelect = document.getElementById('action-obs-operation');
        const testButton = document.getElementById('btn-obs-test');
        if (!operationSelect) return;

        if (existingAction?.operation) {
            operationSelect.value = existingAction.operation;
        }

        if (this.obsHandlers.operationChange) {
            operationSelect.removeEventListener('change', this.obsHandlers.operationChange);
        }
        if (this.obsHandlers.testClick && testButton) {
            testButton.removeEventListener('click', this.obsHandlers.testClick);
        }

        this.obsHandlers.operationChange = () => this.updateObsFieldVisibility();
        this.obsHandlers.testClick = () => this.testObsConnection();

        operationSelect.addEventListener('change', this.obsHandlers.operationChange);
        testButton?.addEventListener('click', this.obsHandlers.testClick);

        this.updateObsFieldVisibility();
    }

    updateObsFieldVisibility() {
        const operation = document.getElementById('action-obs-operation')?.value;
        if (!operation) return;

        const sceneGroup = document.getElementById('obs-scene-group');
        const sourceGroup = document.getElementById('obs-source-group');
        const visibleGroup = document.getElementById('obs-visible-group');

        const needsScene = operation === 'set_scene' || operation === 'set_source_visibility';
        const needsSource = operation === 'set_source_visibility';

        if (sceneGroup) sceneGroup.style.display = needsScene ? 'block' : 'none';
        if (sourceGroup) sourceGroup.style.display = needsSource ? 'block' : 'none';
        if (visibleGroup) visibleGroup.style.display = needsSource ? 'block' : 'none';
    }

    async testObsConnection() {
        const resultBox = document.getElementById('obs-test-result');
        if (!resultBox) return;

        const payload = {
            host: document.getElementById('action-obs-host')?.value.trim() || '',
            port: document.getElementById('action-obs-port')?.value.trim() || '',
            password: document.getElementById('action-obs-password')?.value || ''
        };

        resultBox.style.color = '#999';
        resultBox.textContent = '⏳ Connecting to OBS...';

        try {
            const response = await fetch(`${this.actions.serverUrl}/api/obs-status`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload)
            });
            const result = await response.json();

            if (result.success && result.connected) {
                const version = result.obs_version ? ` - OBS ${result.obs_version}` : '';
                const recording = result.recording ? ' (Recording)' : '';
                resultBox.style.color = '#28a745';
                resultBox.textContent = `✅ Connected${version}${recording}`;
            } else {
                resultBox.style.color = '#dc3545';
                resultBox.textContent = `❌ ${result.error || 'OBS not reachable'}`;
            }
        } catch (error) {
            resultBox.style.color = '#dc3545';
            resultBox.textContent = `❌ ${error.message}`;
        }
    }

    setupHaConfig() {
        const testButton = document.getElementById('btn-ha-test');
        if (testButton) {
            testButton.addEventListener('click', () => this.testHaConnection());
        }

        const urlInput = document.getElementById('action-ha-server-url');
        const tokenInput = document.getElementById('action-ha-server-token');
        const serverResult = document.getElementById('ha-server-result');
        const saveButton = document.getElementById('btn-ha-save-server');

        fetch(`${this.actions.serverUrl}/api/settings`)
            .then((response) => response.json())
            .then((result) => {
                const settings = result.settings || {};
                if (urlInput && settings.ha_url) urlInput.value = settings.ha_url;
                if (serverResult) {
                    serverResult.style.color = settings.ha_token_configured ? '#28a745' : '#999';
                    serverResult.textContent = settings.ha_token_configured
                        ? '✅ Token saved on server'
                        : 'No token saved yet';
                }
            })
            .catch(() => {});

        if (saveButton) {
            saveButton.addEventListener('click', async () => {
                const payload = {};
                if (urlInput) payload.ha_url = urlInput.value.trim();
                if (tokenInput && tokenInput.value) payload.ha_token = tokenInput.value;
                if (serverResult) {
                    serverResult.style.color = '#999';
                    serverResult.textContent = '⏳ Saving…';
                }
                try {
                    const response = await fetch(`${this.actions.serverUrl}/api/settings`, {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify(payload)
                    });
                    const result = await response.json();
                    if (serverResult) {
                        if (result.success) {
                            if (tokenInput) tokenInput.value = '';
                            serverResult.style.color = '#28a745';
                            const saved = result.settings || {};
                            serverResult.textContent = saved.ha_token_configured
                                ? '✅ Saved — token stored on server'
                                : '✅ Saved';
                        } else {
                            serverResult.style.color = '#dc3545';
                            serverResult.textContent = `❌ ${result.error || 'Save failed'}`;
                        }
                    }
                } catch (error) {
                    if (serverResult) {
                        serverResult.style.color = '#dc3545';
                        serverResult.textContent = `❌ ${error.message}`;
                    }
                }
            });
        }

        const loadButton = document.getElementById('btn-ha-load-devices');
        const entitySelect = document.getElementById('action-ha-entity-select');
        if (loadButton && entitySelect) {
            const fillEntitySelect = (entities) => {
                entitySelect.innerHTML = '<option value="">— pick a device —</option>' + entities.map((item) =>
                    `<option value="${this.escapeHtml(item.entity_id)}">${this.escapeHtml(item.name)} (${this.escapeHtml(item.state)})</option>`
                ).join('');
            };

            const loadEntities = async (domain) => {
                const response = await fetch(
                    `${this.actions.serverUrl}/api/ha-entities?domain=${encodeURIComponent(domain)}`);
                return response.json();
            };

            loadButton.addEventListener('click', async () => {
                entitySelect.innerHTML = '<option value="">⏳ Loading…</option>';
                try {
                    const domain = document.getElementById('action-ha-domain')?.value || '';
                    let result = await loadEntities(domain);
                    if (!result.success) {
                        entitySelect.innerHTML = '<option value="">— failed to load —</option>';
                        this.showToast(result.error || 'Failed to load devices', 3000);
                        return;
                    }
                    let entities = result.entities || [];
                    if (!entities.length && domain) {
                        result = await loadEntities('');
                        if (result.success && (result.entities || []).length) {
                            entities = result.entities;
                            this.showToast(`No ${domain} devices — showing all (${entities.length})`, 3000);
                        }
                    }
                    if (!entities.length) {
                        entitySelect.innerHTML = '<option value="">— no devices found —</option>';
                        this.showToast('Home Assistant returned no entities', 3000);
                        return;
                    }
                    fillEntitySelect(entities);
                    this.showToast(`Loaded ${entities.length} devices`, 2000);
                } catch (error) {
                    entitySelect.innerHTML = '<option value="">— failed to load —</option>';
                    this.showToast(error.message, 3000);
                }
            });

            entitySelect.addEventListener('change', () => {
                const entityId = entitySelect.value;
                if (!entityId) return;
                const entityInput = document.getElementById('action-ha-entity');
                if (entityInput) entityInput.value = entityId;
                const domainSelect = document.getElementById('action-ha-domain');
                const prefix = entityId.split('.')[0];
                if (domainSelect && prefix) {
                    const match = Array.from(domainSelect.options).find((opt) => opt.value === prefix);
                    if (match) {
                        domainSelect.value = prefix;
                    } else {
                        const opt = document.createElement('option');
                        opt.value = prefix;
                        opt.textContent = prefix;
                        domainSelect.appendChild(opt);
                        domainSelect.value = prefix;
                    }
                }
            });
        }
    }

    async testHaConnection() {
        const resultBox = document.getElementById('ha-test-result');
        if (!resultBox) return;

        const url = document.getElementById('action-ha-url')?.value.trim() || '';

        resultBox.style.color = '#999';
        resultBox.textContent = '⏳ Connecting to Home Assistant...';

        try {
            const response = await fetch(`${this.actions.serverUrl}/api/ha-status`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ url })
            });
            const result = await response.json();

            if (result.success) {
                resultBox.style.color = '#28a745';
                resultBox.textContent = `✅ ${result.message || 'Connected'}`;
            } else {
                resultBox.style.color = '#dc3545';
                resultBox.textContent = `❌ ${result.error || 'Home Assistant not reachable'}`;
            }
        } catch (error) {
            resultBox.style.color = '#dc3545';
            resultBox.textContent = `❌ ${error.message}`;
        }
    }

    applyButtonChanges() {
        if (!this.selectedButton) return;

        const actionType = document.getElementById('select-action-type').value;

        let action = null;
        if (actionType) {
            try {
                action = this.buildActionFromInputs(actionType);
            } catch (error) {
                this.showToast(error.message, 3000);
                return;
            }
        }

        // Auto-fill empty name/icon from the action before applying.
        if (action) {
            const suggestion = this.suggestLabelIcon(action);
            const labelInput = document.getElementById('input-label');
            const iconInput = document.getElementById('input-icon');
            if (labelInput && !labelInput.value.trim() && suggestion.label) {
                labelInput.value = suggestion.label;
            }
            if (iconInput && !iconInput.value.trim() && suggestion.icon) {
                iconInput.value = suggestion.icon;
            }
        }

        const label = document.getElementById('input-label').value;
        const icon = document.getElementById('input-icon').value;
        const color = document.getElementById('input-color').value;

        this.deck.updateButton(this.selectedButton.index, {
            label,
            icon,
            color,
            action
        });

        // Handle widgets
        if (actionType === 'widget') {
            const widgetType = document.getElementById('action-widget-type').value;
            this.liveKeys.registerWidget(this.selectedButton.index, widgetType, this.buildWidgetConfig(widgetType));
        } else {
            this.liveKeys.unregisterWidget(this.selectedButton.index);
        }

        this.updateButtonPreview();
        if (this.profiles) {
            this.profiles.saveCurrentProfile();
        }
        this.showToast('Changes applied & synced');
    }

    buildActionFromInputs(actionType) {
        const actions = {
            'open_url': () => {
                const action = { type: 'open_url', url: document.getElementById('action-url').value };
                const browser = (document.getElementById('action-browser')?.value || '').trim();
                if (browser) action.browser = browser;
                return action;
            },
            'open_app': () => ({ type: 'open_app', app: document.getElementById('action-app').value }),
            'run_command': () => ({
                type: 'run_command',
                command: document.getElementById('action-command').value,
                shell: document.getElementById('action-shell').value
            }),
            'obs_control': () => {
                const operation = document.getElementById('action-obs-operation').value;
                const action = {
                    type: 'obs_control',
                    operation,
                    host: document.getElementById('action-obs-host')?.value.trim() || '',
                    port: document.getElementById('action-obs-port')?.value.trim() || '',
                    password: document.getElementById('action-obs-password')?.value || ''
                };
                if (operation === 'set_scene' || operation === 'set_source_visibility') {
                    action.scene = document.getElementById('action-obs-scene')?.value.trim() || '';
                }
                if (operation === 'set_source_visibility') {
                    action.source = document.getElementById('action-obs-source')?.value.trim() || '';
                    action.visible = document.getElementById('action-obs-visible')?.value !== 'false';
                }
                return action;
            },
            'copy_text': () => ({ type: 'copy_text', text: document.getElementById('action-text').value }),
            'keyboard_shortcut': () => ({ type: 'keyboard_shortcut', keys: document.getElementById('action-keys').value.trim() }),
            'home_assistant': () => {
                const service = document.getElementById('action-ha-service')?.value.trim() || '';
                const entity_id = document.getElementById('action-ha-entity')?.value.trim() || '';
                if (!service || !entity_id) {
                    throw new Error('Home Assistant needs a Service (e.g. toggle) and an Entity ID — pick one from "Load devices"');
                }
                const action = {
                    type: 'home_assistant',
                    domain: document.getElementById('action-ha-domain')?.value || 'light',
                    service,
                    entity_id,
                    url: document.getElementById('action-ha-url')?.value.trim() || ''
                };
                const data = document.getElementById('action-ha-data')?.value.trim() || '';
                if (data) action.data = data;
                return action;
            },
            'http_check': () => ({ type: 'http_check', url: document.getElementById('action-url').value }),
            'ping': () => ({ type: 'ping', host: document.getElementById('action-host').value }),
            'docker_command': () => ({
                type: 'docker_command',
                dockerAction: document.getElementById('action-docker-action').value,
                container: document.getElementById('action-container').value
            }),
            'switch_profile': () => ({ type: 'switch_profile', name: document.getElementById('action-profile-name').value }),
            'audio_volume': () => {
                const operation = document.getElementById('action-audio-volume-op')?.value || 'volume_up';
                const action = { type: 'audio_volume', operation };
                if (operation === 'volume_up' || operation === 'volume_down') {
                    const step = parseInt(document.getElementById('action-audio-step')?.value, 10);
                    action.step = Math.max(1, Math.min(50, Number.isFinite(step) ? step : 10));
                } else if (operation === 'set') {
                    const level = parseInt(document.getElementById('action-audio-level')?.value, 10);
                    action.level = Math.max(0, Math.min(100, Number.isFinite(level) ? level : 50));
                }
                return action;
            },
            'audio_output': () => {
                const operation = document.getElementById('action-audio-output-op')?.value || 'next';
                const action = { type: 'audio_output', operation };
                if (operation === 'set') {
                    const picker = document.getElementById('action-audio-device');
                    const deviceId = picker?.value || '';
                    if (!deviceId) {
                        throw new Error('Select an audio output device first (refresh devices in Settings → Audio)');
                    }
                    action.device_id = deviceId;
                    const name = picker?.selectedOptions?.[0]?.dataset?.name;
                    if (name) action.device_name = name;
                }
                return action;
            },
            'calendar': () => ({ type: 'calendar' }),
            'spotify': () => ({
                type: 'spotify',
                operation: document.getElementById('action-spotify-operation')?.value || 'toggle',
            }),
            'music': () => ({ type: 'music' }),
            'ws2812': () => ({
                type: 'ws2812',
                mode: document.getElementById('action-led-mode')?.value || 'rainbow',
                preset: document.getElementById('action-led-preset')?.value || '',
                index: Math.max(0, Math.min(63, parseInt(document.getElementById('action-led-index')?.value, 10) || 0)),
                color: document.getElementById('action-led-color')?.value || '#008080',
                brightness: Math.max(0, Math.min(80, parseInt(document.getElementById('action-led-brightness')?.value, 10) || 40))
            }),
            'macro': () => {
                const steps = [];
                document.querySelectorAll('#macro-steps-list .macro-step').forEach((row) => {
                    const type = row.querySelector('.macro-step-type').value;
                    const value = row.querySelector('.macro-step-value').value.trim();
                    const delay = parseInt(row.querySelector('.macro-step-delay').value, 10) || 0;
                    const step = { type };
                    if (type === 'keyboard_shortcut') step.keys = value;
                    else if (type === 'open_app') step.app = value;
                    else if (type === 'open_url') step.url = value;
                    else if (type === 'run_command') step.command = value;
                    else if (type === 'copy_text') step.text = value;
                    else if (type === 'home_assistant') {
                        const m = value.match(/^([a-z_]+)\.([a-z_0-9]+)\s*:\s*([a-z_]+\.[a-z0-9_]+)$/i);
                        if (!m) {
                            throw new Error('Home Assistant macro step must look like: domain.service:entity_id (e.g. light.toggle:light.bedroom)');
                        }
                        step.domain = m[1].toLowerCase();
                        step.service = m[2].toLowerCase();
                        step.entity_id = m[3].toLowerCase();
                    }
                    else if (type === 'delay') step.ms = parseInt(value, 10) || 0;
                    else if (type === 'audio_volume') {
                        const parts = value.toLowerCase().split(/\s+/).filter(Boolean);
                        const aliases = {
                            up: 'volume_up', volume_up: 'volume_up', increase: 'volume_up',
                            down: 'volume_down', volume_down: 'volume_down', decrease: 'volume_down',
                            toggle: 'toggle_mute', toggle_mute: 'toggle_mute', mute_toggle: 'toggle_mute',
                            mute: 'mute', unmute: 'unmute', set: 'set'
                        };
                        const operation = aliases[parts[0]] || 'toggle_mute';
                        step.operation = operation;
                        if (operation === 'volume_up' || operation === 'volume_down') {
                            const stepSize = parseInt(parts[1], 10);
                            step.step = Math.max(1, Math.min(50, Number.isFinite(stepSize) ? stepSize : 10));
                        } else if (operation === 'set') {
                            const level = parseInt(parts[1], 10);
                            if (!Number.isFinite(level) || level < 0 || level > 100) {
                                throw new Error('Audio macro step "set" needs a level 0–100 (e.g. set 50)');
                            }
                            step.level = level;
                        }
                    } else if (type === 'audio_output') {
                        const raw = value.trim();
                        const lower = raw.toLowerCase();
                        if (lower.startsWith('set ')) {
                            const device = raw.slice(4).trim();
                            if (!device) throw new Error('Audio output macro step "set" needs a device id or name');
                            step.operation = 'set';
                            step.device_name = device;
                        } else if (['previous', 'prev', 'next'].includes(lower)) {
                            step.operation = lower === 'prev' ? 'previous' : lower;
                        } else {
                            step.operation = 'next';
                        }
                    }
                    if (delay > 0 && type !== 'delay') step.delay = Math.min(delay, 10000);
                    if (type && (value || type === 'delay')) steps.push(step);
                });
                return { type: 'macro', steps };
            }
        };

        return actions[actionType] ? actions[actionType]() : null;
    }

    async testButtonAction() {
        if (!this.selectedButton) return;

        this.applyButtonChanges();
        await this.actions.executeAction(this.selectedButton);
    }

    syncProfileBgPicker() {
        const bg = this.profiles?.currentProfile?.backgroundColor || '#1a1a2e';
        const picker = document.getElementById('profile-bg-color');
        const text = document.getElementById('profile-bg-color-text');
        if (picker) picker.value = /^#[0-9a-fA-F]{6}$/.test(bg) ? bg : '#1a1a2e';
        if (text) text.value = picker ? picker.value : bg;
    }

    applyProfileBg(color, source) {
        if (!/^#[0-9a-fA-F]{6}$/.test(color || '')) return;
        const picker = document.getElementById('profile-bg-color');
        const text = document.getElementById('profile-bg-color-text');
        if (picker && source !== picker) picker.value = color;
        if (text && source !== text) text.value = color;
        if (this.profiles?.currentProfile) {
            this.profiles.currentProfile.backgroundColor = color;
            this.profiles.saveCurrentProfile();
        }
    }

    refreshProfilesList() {
        const listContainer = document.getElementById('profiles-list');
        if (!listContainer) return;

        this.syncProfileBgPicker();
        listContainer.innerHTML = '';

        const profiles = this.profiles.getAllProfiles();
        if (!profiles.length) {
            listContainer.innerHTML = '<p class="history-empty">No profiles yet. Click "+ New Profile".</p>';
            return;
        }
        profiles.forEach(profile => {
            const item = document.createElement('div');
            item.className = 'profile-item';
            if (this.profiles.currentProfile?.name === profile.name) {
                item.classList.add('active');
            }

            item.innerHTML = `
                <div class="profile-info">
                    <div class="profile-name">${this.escapeHtml(profile.name)}</div>
                    <div class="profile-meta">${profile.size} - ${profile.buttons?.length || 0} buttons</div>
                </div>
                <div class="profile-actions">
                    <button class="btn-icon btn-load" title="Load" data-name="${this.escapeHtml(profile.name)}">📂</button>
                    <button class="btn-icon btn-delete" title="Delete" data-name="${this.escapeHtml(profile.name)}">🗑️</button>
                </div>
            `;

            item.querySelector('.btn-load').addEventListener('click', () => {
                this.profiles.loadProfile(profile.name);
                this.refreshProfilesList();
            });

            item.querySelector('.btn-delete').addEventListener('click', () => {
                if (confirm(`Delete profile "${profile.name}"?`)) {
                    this.profiles.deleteProfile(profile.name);
                    this.refreshProfilesList();
                }
            });

            listContainer.appendChild(item);
        });
    }

    async loadHomeSettings() {
        try {
            const response = await fetch(`${this.actions.serverUrl}/api/settings`);
            const result = await response.json();
            const settings = result.settings || {};
            const setVal = (id, value) => {
                const el = document.getElementById(id);
                if (el) el.value = value ?? '';
            };
            setVal('home-city', settings.home_city || '');
            setVal('home-country', settings.home_country || '');
            setVal('home-lat', settings.home_lat ?? '');
            setVal('home-lon', settings.home_lon ?? '');
            const method = document.getElementById('home-prayer-method');
            if (method) method.value = String(settings.prayer_method ?? 5);
            const brightness = document.getElementById('home-brightness');
            const brightnessVal = document.getElementById('home-brightness-val');
            if (brightness) {
                brightness.value = settings.brightness ?? 100;
                if (brightnessVal) brightnessVal.textContent = brightness.value;
            }
            await this.loadHomeSlots(settings.home_slots || []);
            const renderPages = document.getElementById('profile-render-pages');
            if (renderPages) renderPages.checked = !!settings.render_pages;
        } catch (error) {
            console.warn('Failed to load home settings', error);
        }
        this.refreshHomePreview();
    }

    profileNames() {
        const names = (this.profiles?.profiles || []).map((p) => p?.name).filter(Boolean);
        return [...new Set(names)];
    }

    fillSlotSelect(select, names, current) {
        select.innerHTML = '<option value="">— auto (first profiles) —</option>' + names.map((name) =>
            `<option value="${this.escapeHtml(name)}"${name === current ? ' selected' : ''}>${this.escapeHtml(name)}</option>`
        ).join('');
        if (current && !names.includes(current)) {
            const extra = document.createElement('option');
            extra.value = current;
            extra.textContent = `${current} (missing)`;
            extra.selected = true;
            select.appendChild(extra);
        } else {
            select.value = current || '';
        }
    }

    async loadHomeSlots(savedSlots = []) {
        const selects = [0, 1, 2, 3].map((i) => document.getElementById(`home-slot-${i}`));
        if (selects.some((el) => !el)) return;
        let names = [];
        try {
            const response = await fetch(`${this.actions.serverUrl}/api/profiles`);
            const result = await response.json();
            if (result.success && Array.isArray(result.profiles)) {
                names = result.profiles.filter((name) => name);
            }
        } catch (error) {
            console.warn('Failed to load profile names', error);
        }
        if (!names.length) {
            names = this.profileNames();
        }
        selects.forEach((select, i) => {
            this.fillSlotSelect(select, names, savedSlots[i] || names[i] || '');
        });
    }

    refreshHomeSlots(renameMap = null) {
        // Rebuild slot dropdowns from the live profile list whenever
        // profiles change — never clobber the user's current picks.
        const selects = [0, 1, 2, 3].map((i) => document.getElementById(`home-slot-${i}`));
        if (selects.some((el) => !el)) return;
        const names = this.profileNames();
        if (!names.length) return;
        selects.forEach((select) => {
            let current = select.value || '';
            if (renameMap && renameMap[current]) {
                current = renameMap[current];
            }
            this.fillSlotSelect(select, names, current);
        });
    }

    async saveHomeSettings() {
        const val = (id) => document.getElementById(id)?.value.trim() || '';
        const payload = {
            home_city: val('home-city'),
            home_country: val('home-country'),
            home_lat: val('home-lat'),
            home_lon: val('home-lon'),
            prayer_method: parseInt(document.getElementById('home-prayer-method')?.value, 10) || 5,
            brightness: parseInt(document.getElementById('home-brightness')?.value, 10) || 100,
            render_pages: document.getElementById('profile-render-pages')?.checked === true,
            home_slots: [0, 1, 2, 3].map((i) => document.getElementById(`home-slot-${i}`)?.value || '')
        };
        try {
            const response = await fetch(`${this.actions.serverUrl}/api/settings`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload)
            });
            const result = await response.json();
            if (!result.success) {
                throw new Error(result.error || 'Save failed');
            }
            this.showToast('Home settings saved');
            this.refreshHomePreview();
        } catch (error) {
            this.showToast(error.message, 3000);
        }
    }

    async refreshHomePreview() {
        const preview = document.getElementById('home-preview');
        if (!preview) return;
        try {
            const response = await fetch(`${this.actions.serverUrl}/api/home-info`);
            const info = await response.json();
            if (!info.success) {
                throw new Error(info.error || 'Preview unavailable');
            }
            const temp = info.temp_c != null ? `${Math.round(info.temp_c)}C` : '--';
            const prayer = info.next_prayer ? `${info.next_prayer} ${info.next_prayer_time || ''}`.trim() : '--';
            preview.textContent = `Home preview: ${info.date || '--'} · ${temp} · ${prayer}`;
        } catch (error) {
            preview.textContent = 'Home preview: unavailable (is the server running?)';
        }
    }

    showToast(message, duration = 2000) {
        const toast = document.createElement('div');
        toast.className = 'toast-notification';
        toast.textContent = message;
        document.body.appendChild(toast);

        setTimeout(() => toast.classList.add('show'), 10);
        setTimeout(() => {
            toast.classList.remove('show');
            setTimeout(() => toast.remove(), 300);
        }, duration);
    }

    escapeHtml(text) {
        const div = document.createElement('div');
        div.textContent = text;
        return div.innerHTML;
    }
}

// Export for use in other modules
if (typeof module !== 'undefined' && module.exports) {
    module.exports = StudioUI;
}
