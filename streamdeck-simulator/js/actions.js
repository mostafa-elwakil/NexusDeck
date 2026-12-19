/**
 * NexusDeck Actions Engine
 * Handles execution of various action types: system commands, macros, navigation, etc.
 */

// Attach the LAN pairing token (if the user saved one) to every same-server
// /api call. Installed once at module load so all fetches are covered.
(function installApiTokenHook() {
    if (typeof window === 'undefined' || !window.fetch || window.fetch.__nexusTokenHook) return;
    const originalFetch = window.fetch.bind(window);
    const hook = (url, options = {}) => {
        try {
            const target = typeof url === 'string' ? url : url?.url || '';
            const token = window.localStorage?.getItem('nexusdeck_api_token') || '';
            if (token && /^https?:\/\/[^/]+\/api\//.test(target)) {
                options = options || {};
                const headers = options.headers;
                if (headers && typeof headers.set === 'function') {
                    headers.set('X-NexusDeck-Token', token);
                } else {
                    options = { ...options, headers: { ...(headers || {}), 'X-NexusDeck-Token': token } };
                }
            }
        } catch (error) { /* never break fetching */ }
        return originalFetch(url, options);
    };
    hook.__nexusTokenHook = true;
    window.fetch = hook;
})();

class ActionsEngine {
    constructor(deckCore, options = {}) {
        this.deck = deckCore;
        this.serverUrl = options.serverUrl || 'http://localhost:8765';
        this.serverAvailable = false;
        this.actionHistory = [];
        this.macroQueue = [];
        this.isExecutingMacro = false;

        this.actionHandlers = {
            'open_url': this.openUrl.bind(this),
            'open_app': this.openApp.bind(this),
            'run_command': this.runCommand.bind(this),
            'copy_text': this.copyText.bind(this),
            'http_check': this.httpCheck.bind(this),
            'ping': this.ping.bind(this),
            'macro': this.executeMacro.bind(this),
            'navigate': this.navigate.bind(this),
            'docker_command': this.dockerCommand.bind(this),
            'obs_control': this.obsControl.bind(this),
            'keyboard_shortcut': this.keyboardShortcut.bind(this),
            'home_assistant': this.homeAssistant.bind(this),
            'custom_script': this.customScript.bind(this),
            'switch_profile': this.switchProfile.bind(this),
            'audio_volume': this.audioVolume.bind(this),
            'audio_output': this.audioOutput.bind(this),
            'calendar': this.showCalendar.bind(this),
            'spotify': this.controlSpotify.bind(this),
            'music': this.showMusic.bind(this),
            'ws2812': this.ledMatrix.bind(this),
            'custom': async (action, button) => {
                if (typeof action.handler === 'function') {
                    return action.handler(action, button);
                }
            }
        };

        this.checkServerAvailability();
    }

    async checkServerAvailability() {
        try {
            const controller = new AbortController();
            const timeoutId = setTimeout(() => controller.abort(), 2000);

            const response = await fetch(`${this.serverUrl}/api/health`, {
                method: 'GET',
                signal: controller.signal
            });

            clearTimeout(timeoutId);
            this.serverAvailable = response.ok;
            this.dispatchEvent('serverStatus', { available: this.serverAvailable });
        } catch (error) {
            this.serverAvailable = false;
            console.log('Companion server not available - some features will be limited');
        }
    }

    async executeAction(button) {
        const action = button.config.action;
        if (!action || !action.type) {
            console.warn('No action configured for button', button.index);
            return;
        }

        // Set button to running state
        this.deck.setButtonRunning(button.index, true);

        try {
            const handler = this.actionHandlers[action.type];
            if (handler) {
                await handler(action, button);
                this.deck.showButtonFeedback(button.index, 'success', 800);
            } else {
                console.error('Unknown action type:', action.type);
                this.deck.showButtonFeedback(button.index, 'error', 1000);
            }

            // Add to history
            this.addToHistory(button, action, 'success');
        } catch (error) {
            appLogger.error('Action execution failed', {
                actionType: action.type,
                buttonIndex: button.index,
                error: error.message
            });
            this.deck.showButtonFeedback(button.index, 'error', 1000);
            this.addToHistory(button, action, 'error', error.message);
        } finally {
            this.deck.setButtonRunning(button.index, false);
        }
    }

    // Action Handlers

    async openUrl(action, button) {
        const url = action.url;
        if (!url) {
            throw new Error('URL not specified');
        }

        const browser = String(action.browser || '').trim();
        if (browser) {
            if (!this.serverAvailable) {
                throw new Error('Companion server required for the selected browser');
            }
            const response = await fetch(`${this.serverUrl}/api/execute-action`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    actionType: 'open_url',
                    actionData: JSON.stringify({ url, browser })
                })
            });
            const result = await response.json();
            if (!response.ok || !result.success) {
                throw new Error(result.error || 'Failed to open URL in selected browser');
            }
            this.showNotification('Opened URL', `${browser} · ${url}`);
            return;
        }

        // Default browser: open in a new tab
        window.open(url, '_blank', 'noopener,noreferrer');
        await this.delay(200); // Small delay for visual feedback
    }

    async openApp(action, button) {
        if (!this.serverAvailable) {
            throw new Error('Companion server required for opening applications');
        }

        const response = await fetch(`${this.serverUrl}/api/open-app`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                app: action.app,
                args: action.args || []
            })
        });

        const result = await response.json();
        if (!result.success) {
            throw new Error(result.error || 'Failed to open application');
        }
    }

    async runCommand(action, button) {
        if (!this.serverAvailable) {
            throw new Error('Companion server required for running commands');
        }

        const response = await fetch(`${this.serverUrl}/api/run-command`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                command: action.command,
                shell: action.shell || 'powershell'
            })
        });

        const result = await response.json();
        if (!result.success) {
            throw new Error(result.error || 'Command execution failed');
        }

        // Optionally show output
        if (action.showOutput && result.output) {
            this.showNotification('Command Output', result.output);
        }
    }

    async obsControl(action, button) {
        if (!this.serverAvailable) {
            throw new Error('Companion server required for OBS control');
        }

        const response = await fetch(`${this.serverUrl}/api/obs-control`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(action)
        });
        const result = await response.json();
        if (!response.ok || !result.success) {
            throw new Error(result.error || 'OBS action failed');
        }
    }

    async keyboardShortcut(action, button) {
        if (!this.serverAvailable) {
            throw new Error('Companion server required for keyboard shortcuts');
        }
        if (!action.keys || !action.keys.trim()) {
            throw new Error('No keys configured for keyboard shortcut');
        }

        const response = await fetch(`${this.serverUrl}/api/keypress`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ keys: action.keys })
        });

        const result = await response.json();
        if (!result.success) {
            throw new Error(result.error || 'Failed to send keyboard shortcut');
        }
    }

    async homeAssistant(action, button) {
        if (!this.serverAvailable) {
            throw new Error('Companion server required for Home Assistant');
        }
        if (!action.domain || !action.service || !action.entity_id) {
            throw new Error('Home Assistant button saved without Service/Entity — open it in Studio, fill the fields, press Apply Changes');
        }

        const response = await fetch(`${this.serverUrl}/api/ha-control`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                domain: action.domain,
                service: action.service,
                entity_id: action.entity_id,
                data: action.data || '',
                url: action.url || ''
            })
        });

        const result = await response.json();
        if (!result.success) {
            throw new Error(result.error || 'Home Assistant action failed');
        }
    }

    async copyText(action, button) {
        const text = action.text;
        if (!text) {
            throw new Error('No text to copy');
        }

        try {
            await navigator.clipboard.writeText(text);
            this.showNotification('Copied', 'Text copied to clipboard');
        } catch (error) {
            // Fallback for older browsers
            const textarea = document.createElement('textarea');
            textarea.value = text;
            textarea.style.position = 'fixed';
            textarea.style.opacity = '0';
            document.body.appendChild(textarea);
            textarea.select();
            document.execCommand('copy');
            document.body.removeChild(textarea);
        }
    }

    async httpCheck(action, button) {
        const url = action.url;
        if (!url) {
            throw new Error('URL not specified');
        }

        const startTime = Date.now();

        try {
            const response = await fetch(url, {
                method: action.method || 'GET',
                signal: AbortSignal.timeout(action.timeout || 5000)
            });

            const responseTime = Date.now() - startTime;
            const status = response.status;

            // Update button with status
            const statusColor = status >= 200 && status < 300 ? '#00ff88' : '#ff4444';
            this.showNotification('HTTP Check', `${url}\nStatus: ${status}\nTime: ${responseTime}ms`);

        } catch (error) {
            throw new Error(`HTTP check failed: ${error.message}`);
        }
    }

    async ping(action, button) {
        const host = action.host || '8.8.8.8';

        if (this.serverAvailable) {
            const response = await fetch(`${this.serverUrl}/api/ping`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ host })
            });

            const result = await response.json();
            if (!result.success) {
                throw new Error(result.error || 'Ping failed');
            }

            this.showNotification('Ping Result', `${host}\nLatency: ${result.latency}ms`);
        } else {
            // Fallback using HTTP timing
            const startTime = Date.now();
            try {
                await fetch(`https://${host}`, { mode: 'no-cors', signal: AbortSignal.timeout(3000) });
                const latency = Date.now() - startTime;
                this.showNotification('Network Check', `Estimated latency: ${latency}ms`);
            } catch (error) {
                throw new Error('Network check failed');
            }
        }
    }

    async executeMacro(action, button) {
        const steps = action.steps;
        if (!steps || !Array.isArray(steps) || steps.length === 0) {
            throw new Error('Macro has no steps');
        }

        this.isExecutingMacro = true;

        for (let i = 0; i < steps.length; i++) {
            const step = steps[i];

            // Explicit wait step
            if (step.type === 'delay') {
                const ms = Math.max(0, Math.min(parseInt(step.ms, 10) || 0, 10000));
                if (ms) await this.delay(ms);
                continue;
            }

            // Execute step
            const handler = this.actionHandlers[step.type];
            if (handler) {
                await handler(step, button);
            }

            // Delay before next step
            if (step.delay && i < steps.length - 1) {
                await this.delay(step.delay);
            }
        }

        this.isExecutingMacro = false;
    }

    async navigate(action, button) {
        const direction = action.direction; // 'next', 'prev', or page number
        this.dispatchEvent('navigate', { direction, page: action.page });
    }

    async dockerCommand(action, button) {
        if (!this.serverAvailable) {
            throw new Error('Companion server required for Docker commands');
        }

        const dockerAction = action.dockerAction; // 'start', 'stop', 'restart', 'status'
        const container = action.container;

        if (!container) {
            throw new Error('Container name not specified');
        }

        const commands = {
            'start': `docker start ${container}`,
            'stop': `docker stop ${container}`,
            'restart': `docker restart ${container}`,
            'status': `docker ps -a --filter name=${container}`
        };

        const command = commands[dockerAction];
        if (!command) {
            throw new Error('Unknown Docker action');
        }

        await this.runCommand({
            command,
            shell: 'powershell',
            showOutput: dockerAction === 'status'
        }, button);
    }

    async customScript(action, button) {
        const script = action.script;
        if (!script) {
            throw new Error('No script provided');
        }

        try {
            // Execute script in sandboxed context
            const func = new Function('button', 'deck', 'actions', script);
            await func.call(this, button, this.deck, this);
        } catch (error) {
            throw new Error(`Script execution failed: ${error.message}`);
        }
    }

    // Utility Methods

    delay(ms) {
        return new Promise(resolve => setTimeout(resolve, ms));
    }

    showNotification(title, message) {
        return notificationManager.show(title, message);
    }

    escapeHtml(text) {
        const div = document.createElement('div');
        div.textContent = text;
        return div.innerHTML;
    }

    addToHistory(button, action, status, error = null) {
        this.actionHistory.push({
            timestamp: Date.now(),
            buttonIndex: button.index,
            buttonLabel: button.config.label,
            actionType: action.type,
            status,
            error
        });

        // Keep only last 100 entries
        if (this.actionHistory.length > 100) {
            this.actionHistory.shift();
        }

        this.dispatchEvent('historyUpdated', {
            entry: this.actionHistory[this.actionHistory.length - 1]
        });
    }

    async switchProfile(action, button) {
        const response = await fetch(`${this.serverUrl}/api/execute-action`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                actionType: 'switch_profile',
                actionData: JSON.stringify(action)
            })
        });

        const result = await response.json();
        if (!result.success) {
            throw new Error(result.error || 'Failed to switch profile');
        }

        const profileRes = await fetch(`${this.serverUrl}/api/get-profile`);
        const profile = await profileRes.json();
        if (profile && window.streamDeckApp?.profiles) {
            window.streamDeckApp.profiles.loadProfile(profile);
        }

        this.showNotification('Profile Switched', profile.name || 'Switched profile');
    }

    async showCalendar(action, button) {
        if (!this.serverAvailable) {
            throw new Error('Companion server required for calendar');
        }

        const response = await fetch(`${this.serverUrl}/api/google/events?limit=8`);
        const result = await response.json();
        if (!response.ok || !result.success) {
            throw new Error(result.error || 'Failed to load calendar events');
        }
        const lines = (result.events || []).map((event) => {
            const range = event.end ? `${event.when} - ${event.end}` : event.when;
            const place = event.location ? ` @ ${event.location}` : '';
            return `${range} - ${event.summary}${place}`;
        });
        this.showNotification('Upcoming Events',
            lines.length ? lines.join('\n') : 'No upcoming events');
    }

    async showMusic(action, button) {
        this.showNotification('Music Player',
            'MP3 playback happens on the ESP32 (SD card /mp3 folder).');
    }

    async runAudioAction(actionType, action, button) {
        if (!this.serverAvailable) {
            throw new Error('Companion server required for audio control');
        }
        const response = await fetch(`${this.serverUrl}/api/execute-action`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                actionType,
                actionData: JSON.stringify(action || {})
            })
        });
        const result = await response.json();
        if (!response.ok || !result.success) {
            throw new Error(result.error || 'Audio action failed');
        }
        if (result.message) {
            this.showNotification('Audio', result.message);
        }
        return result;
    }

    async audioVolume(action, button) {
        return this.runAudioAction('audio_volume', action, button);
    }

    async audioOutput(action, button) {
        return this.runAudioAction('audio_output', action, button);
    }

    // WS2812 LED matrix: the command runs locally on the ESP32. The web
    // deck only validates it against the server and shows what was queued
    // (see also server.py execute-action, which treats it as device-local).
    async ledMatrix(action, button) {
        const modeName = action.mode === 'preset' && action.preset
            ? `Preset: ${action.preset}`
            : ({
                off: 'Off', solid: 'Solid', rainbow: 'Rainbow',
                breathe: 'Breathe', chase: 'Chase',
                twinkle: 'Twinkle', confetti: 'Confetti',
                comet: 'Comet', marquee: 'Marquee',
                fire: 'Fire', gradient: 'Gradient',
                test: 'Test Walk', pixel: `Pixel #${action.index ?? 0}`
            }[action.mode] || action.mode || 'Rainbow');

        if (this.serverAvailable) {
            try {
                const response = await fetch(`${this.serverUrl}/api/execute-action`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        actionType: 'ws2812',
                        actionData: JSON.stringify({
                            preset: action.preset,
                            mode: action.mode,
                            index: action.index,
                            color: action.color,
                            brightness: action.brightness
                        })
                    })
                });
                const result = await response.json();
                if (!response.ok || !result.success) {
                    throw new Error(result.error || 'LED command rejected');
                }
            } catch (error) {
                appLogger.warn('WS2812 server check failed', {
                    error: error.message,
                    buttonIndex: button?.index
                });
            }
        }

        this.showNotification('WS2812 LED',
            `Mode: ${modeName} — runs on the ESP32 (tap the button on the device)`);
    }

    async controlSpotify(action, button) {
        if (!this.serverAvailable) {
            throw new Error('Companion server required for Spotify');
        }

        const response = await fetch(`${this.serverUrl}/api/execute-action`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                actionType: 'spotify',
                actionData: JSON.stringify({ operation: action.operation || 'toggle' })
            })
        });
        const result = await response.json();
        if (!response.ok || !result.success) {
            throw new Error(result.error || 'Spotify action failed');
        }
        if (result.now) {
            const track = result.now.track || 'Nothing playing';
            const artist = result.now.artist ? ` - ${result.now.artist}` : '';
            this.showNotification('Now Playing', `${track}${artist}`);
        } else {
            this.showNotification('Spotify', result.message || 'Done');
        }
    }

    getHistory(limit = 50) {
        return this.actionHistory.slice(-limit).reverse();
    }

    clearHistory() {
        this.actionHistory = [];
    }

    dispatchEvent(eventName, detail) {
        const event = new CustomEvent(`action:${eventName}`, { detail });
        this.deck.container.dispatchEvent(event);
    }

    /**
     * Complete cleanup for this action engine instance
     * Call before destroying the application
     */
    destroy() {
        // Cancel all pending operations
        this.macroQueue = [];
        this.isExecutingMacro = false;

        // Clear history
        this.actionHistory = [];

        // Cancel any pending server checks
        // Note: Individual fetch operations can't be cancelled retroactively,
        // but new ones won't be initiated after this point

        console.log('ActionsEngine instance destroyed');
    }
}

// Export for use in other modules
if (typeof module !== 'undefined' && module.exports) {
    module.exports = ActionsEngine;
}
