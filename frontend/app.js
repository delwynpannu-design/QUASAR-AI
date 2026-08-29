/* QUASAR AI — frontend controller */
(function () {
    const $ = id => document.getElementById(id);
    const messagesEl = $('messages');
    const inputEl = $('text-input');
    const sendBtn = $('send-btn');
    const micBtn = $('mic-btn');
    const camBtn = $('cam-btn');
    const camBox = $('cam');
    const camVideo = $('cam-video');
    const lookBtn = $('look-btn');
    const camReadout = $('cam-readout');

    const dBrain = $('d-brain'), dVision = $('d-vision'), dVoice = $('d-voice');

    let ws = null;
    let voiceEnabled = true;
    let camEnabled = false;
    let stream = null;
    let listening = false;
    let llmConnected = false;
    let statusTimer = null;

    const VISION_PROMPT = "You are QUASAR AI looking through the user's webcam. Describe what you see in 2-3 clear, natural sentences. Point out the person, expressions, objects, or surroundings. Be direct and human.";

    // ---------- WebSocket ----------
    function connect() {
        const proto = location.protocol === 'https:' ? 'wss' : 'ws';
        ws = new WebSocket(`${proto}://${location.host}/ws`);
        ws.onopen = () => { renderStatus(); };
        ws.onmessage = ev => {
            try {
                const data = JSON.parse(ev.data);
                handleEvent(data);
            } catch (e) { /* ignore */ }
        };
        ws.onclose = () => {
            const m = addMsg('ai', 'Connection dropped — reconnecting to the reactor...');
            setTimeout(connect, 1500);
        };
    }

    function handleEvent(data) {
        if (data.type === 'welcome') { addMsg('ai', data.text); speak(data.text); }
        else if (data.type === 'tokens') { streamText(data.text); }
        else if (data.type === 'done') { finalizeMsg(); }
        else if (data.type === 'status') { applyStatus(data.data); }
    }

    // ---------- Chat rendering ----------
    let currentMsg = null;
    function addMsg(role, text) {
        const el = document.createElement('div');
        el.className = 'msg ' + role;
        if (role === 'ai') {
            const name = document.createElement('div');
            name.className = 'name';
            name.textContent = 'QUASAR';
            el.appendChild(name);
        }
        const body = document.createElement('span');
        body.textContent = '';
        el.appendChild(body);
        el.dataset.body = '';
        messagesEl.appendChild(el);
        scrollDown();
        return el;
    }

    function streamText(chunk) {
        if (!currentMsg) currentMsg = addMsg('ai', '');
        currentMsg.dataset.body += chunk;
        currentMsg.querySelector('span').textContent = currentMsg.dataset.body;
        if (!currentMsg._caret) {
            const caret = document.createElement('span');
            caret.className = 'caret';
            currentMsg.appendChild(caret);
            currentMsg._caret = caret;
        }
        scrollDown();
    }

    function finalizeMsg(withAction) {
        if (currentMsg) {
            if (currentMsg._caret) currentMsg._caret.remove();
            const full = currentMsg.dataset.body || '';
            if (withAction && typeof withAction === 'string' && withAction.trim()) {
                const a = document.createElement('div');
                a.className = 'actiontag';
                a.textContent = withAction;
                currentMsg.appendChild(a);
            }
            speak(full);
        }
        currentMsg = null;
    }

    function scrollDown() { messagesEl.scrollTop = messagesEl.scrollHeight; }

    // ---------- Send / receive (Browser LLM first, server fallback) ----------
    async function tryBrowserLLM(text) {
        const llm = window.QuasarBrowserLLM;
        if (!llm || !llm.ready || !llm.engine) return false;
        // Use browser brain for chat when server is offline/laptop-safe (no llm_connected) OR as primary
        // Keep intents/web search on server for speed, but let browser handle pure chat
        const isPureChat = !/^(search|google|look up|weather|open |battery|wifi|what.*time|date|joke|system|who are you)/i.test(text.trim());
        if (!isPureChat && llmConnected) return false; // let server handle intents fast
        try {
            if (!currentMsg) currentMsg = addMsg('ai', '');
            else { currentMsg.dataset.body=''; currentMsg.querySelector('span').textContent=''; }
            // streaming via browser LLM
            await llm.chat(text, (tok) => streamText(tok));
            finalizeMsg();
            return true;
        } catch (e) {
            console.warn('Browser LLM failed, fallback to server', e);
            if (currentMsg) { currentMsg.remove(); currentMsg=null; }
            return false;
        }
    }

    async function send(text) {
        text = (text || '').trim();
        if (!text) return;
        const userEl = addMsg('user', text);
        // Render user immediately
        userEl.querySelector('span').textContent = text;
        userEl.dataset.body = text;
        inputEl.value = '';
        // Try browser brain first (works on phone + laptop, no key, no server)
        if (await tryBrowserLLM(text)) return;
        // Fallback to server WebSocket (intents + web search + offline brain)
        if (ws && ws.readyState === WebSocket.OPEN) {
            ws.send(JSON.stringify({ text }));
        } else {
            // No connection + no browser LLM -> local fallback
            addMsg('ai', 'QUASAR offline - reconnecting... Try again in a sec. (Browser brain loading? Check top bar)');
            setTimeout(connect, 800);
        }
    }

    // ---------- Voice: talk like a real person ----------
    let voice = null;
    function pickVoice() {
        const voices = window.speechSynthesis.getVoices();
        if (!voices.length) return;
        const male = voices.find(v => /male/i.test(v.name)) ||
            voices.find(v => /David|James|Guy|Mark/gi.test(v.name)) ||
            voices.find(v => v.lang === 'en-US' && /Microsoft/i.test(v.name)) ||
            voices.find(v => v.lang.startsWith('en'));
        const sys = voices.find(v => v.default);
        voice = male || sys || voices[0];
    }
    if ('speechSynthesis' in window) {
        window.speechSynthesis.onvoiceschanged = pickVoice;
        pickVoice();
        $('d-voice').classList.add('on');
        // iOS quirk: speechSynthesis needs a user gesture before it will speak.
        const primeVoice = () => { try { window.speechSynthesis.resume(); } catch (e) { /* ignore */ } };
        document.addEventListener('pointerdown', primeVoice, { once: true });
        document.addEventListener('keydown', primeVoice, { once: true });
    } else {
        voiceEnabled = false;
    }

    function speak(text) {
        if (!voiceEnabled || !('speechSynthesis' in window)) return;
        if (!text) return;
        try {
            window.speechSynthesis.cancel();
            const u = new SpeechSynthesisUtterance(text);
            if (voice) u.voice = voice;
            u.rate = 1.0;
            u.pitch = 0.85;
            u.lang = voice ? voice.lang : 'en-US';
            const words = text.split(/\s+/).length;
            u.rate = words > 90 ? 1.12 : 1.0;
            window.speechSynthesis.speak(u);
        } catch (e) { /* ignore */ }
    }

    // ---------- Wake word: say "quasar" -> instant wake ----------
    const wakeBtn = $('wake-btn');
    const dWake = $('d-wake');
    let wakeOn = true;          // continuous background listening
    let wakeMic = null;         // the current wake-loop recognizer
    let wakeBusy = false;       // suppress wake while processing a command
    let wakePending = false;    // wake fired, waiting for the user command
    let wakeLooping = false;    // guard against double-starting the loop

    function startWakeLoop() {
        if (!wakeOn || !('webkitSpeechRecognition' in window || 'SpeechRecognition' in window)) {
            if (wakeOn) dWake.classList.add('warn');
            return;
        }
        if (wakeLooping || wakeBusy) return;
        wakeLooping = true;
        dWake.classList.remove('warn');
        dWake.classList.add('on');

        const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
        wakeMic = new SR();
        wakeMic.lang = 'en-US';
        wakeMic.continuous = true;
        wakeMic.interimResults = true;
        wakeMic.maxAlternatives = 1;

        wakeMic.onresult = ev => {
            for (let i = ev.resultIndex; i < ev.results.length; i++) {
                const t = ev.results[i][0].transcript.trim().toLowerCase();
                const m = t.match(/(?:^|\s|\b)(?:hey |ok |yo )?quasar(?:\s|,|!|\.|\?)?\s*(.*)$/i);
                if (m && !wakeBusy) {
                    const rest = (m[1] || '').trim();
                    const bare = !rest || rest.length <= 1 || /^(yes|yeah|you there|are you there|listen)\b/.test(rest);
                    if (bare) {
                        wakePending = true;
                        stopWakeLoop();
                        onWakeDetected();
                    } else {
                        // "quasar open notepad" — command right after wake word
                        wakePending = true;
                        stopWakeLoop();
                        onWakeDetected();
                        send(rest);
                    }
                    return;
                }
            }
        };
        wakeMic.onerror = () => {
            // transient errors: quietly restart later
        };
        wakeMic.onend = () => {
            wakeLooping = false;
            if (wakeOn && !wakeBusy) setTimeout(startWakeLoop, 700);
        };
        try { wakeMic.start(); } catch (e) { wakeLooping = false; }
    }

    function stopWakeLoop() {
        wakeLooping = false;
        if (wakeMic) {
            try { wakeMic.stop(); } catch (e) { /* ignore */ }
            wakeMic = null;
        }
    }

    function onWakeDetected() {
        // instant wake: status, sound + visual surge on the reactor core
        const msg = addMsg('ai', '⚡ Wake word detected.');
        if (window.QUASARCORE && window.QUASARCORE.wake) window.QUASARCORE.wake();
        speak('Yes?');
        setTimeout(() => {
            if (currentMsg) { currentMsg._caret && currentMsg._caret.remove(); }
            currentMsg = null;
            // now listen for the actual command
            startCommandListening();
        }, 250);
    }

    let currentCmdRec = null;
    function startCommandListening() {
        const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
        if (!SR) return;
        try { wakeBusy = true; micBtn.classList.add('active'); } catch (e) {}
        const rec = new SR();
        currentCmdRec = rec;
        rec.lang = 'en-US';
        rec.interimResults = false;
        rec.maxAlternatives = 1;
        rec.onresult = ev => {
            const t = ev.results[0][0].transcript;
            wakeBusy = false;
            micBtn.classList.remove('active');
            send(t);
            rearmWake();
        };
        rec.onend = () => { micBtn.classList.remove('active'); rearmWake(); };
        rec.onerror = () => { micBtn.classList.remove('active'); rearmWake(); };
        try { rec.start(); } catch (e) { wakeBusy = false; rearmWake(); }
    }

    function rearmWake() {
        wakePending = false;
        wakeBusy = false;
        if (wakeOn) setTimeout(startWakeLoop, 600);
    }

    wakeBtn.onclick = () => {
        wakeOn = !wakeOn;
        wakeBtn.classList.toggle('active', wakeOn);
        dWake.classList.toggle('on', wakeOn);
        if (wakeOn) startWakeLoop(); else stopWakeLoop();
    };

    // ---------- Speech Recognition (mic button) ----------
    function startListening() {
        const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
        if (!SR) { alert('Microphone input not supported in this browser. Try Chrome or Edge.'); return; }
        wakeBusy = true;          // pause wake word while a manual command is captured
        stopWakeLoop();
        const rec = new SR();
        rec.lang = 'en-US';
        rec.interimResults = false;
        rec.maxAlternatives = 1;
        rec.onstart = () => { listening = true; micBtn.classList.add('active'); };
        rec.onresult = ev => {
            const t = ev.results[0][0].transcript;
            wakeBusy = false;
            send(t);
            rearmWake();
        };
        rec.onend = () => { listening = false; micBtn.classList.remove('active'); rearmWake(); };
        rec.onerror = e => { listening = false; micBtn.classList.remove('active'); rearmWake(); };
        try { rec.start(); } catch (e) { micBtn.classList.remove('active'); rearmWake(); }
    }

    // ---------- Camera ----------
    async function toggleCamera() {
        camEnabled = !camEnabled;
        document.body.classList.toggle('cam-open', camEnabled);
        if (camEnabled) {
            try {
                stream = await navigator.mediaDevices.getUserMedia({ video: { width: { ideal: 640 }, height: { ideal: 480 } }, audio: false });
                camVideo.srcObject = stream;
                camBox.style.display = 'block';
                camBtn.classList.add('active');
                dVision.classList.add('on');
            } catch (e) {
                camEnabled = false;
                alert('Camera access denied. Allow it in the browser to let QUASAR see.');
            }
        } else {
            if (stream) stream.getTracks().forEach(t => t.stop());
            camBox.style.display = 'none';
            camBtn.classList.remove('active');
            dVision.classList.remove('on');
        }
    }

    function captureFrame() {
        const c = document.createElement('canvas');
        c.width = camVideo.videoWidth || 640;
        c.height = camVideo.videoHeight || 480;
        c.getContext('2d').drawImage(camVideo, 0, 0, c.width, c.height);
        return c.toDataURL('image/jpeg', 0.75).split(',')[1];
    }

    function look() {
        if (!camEnabled) { send("turn on your camera and look at what is in front of me"); return; }
        const b64 = captureFrame();
        camReadout.textContent = 'QUASAR is analyzing...';
        camReadout.style.display = 'block';
        fetch('/api/vision', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ image: b64, prompt: VISION_PROMPT })
        })
            .then(r => r.json())
            .then(d => {
                camReadout.textContent = d.reply || 'No interpretation returned.';
                addMsg('ai', '👁 Seeing through the camera: ' + camReadout.textContent);
                speak('I can see you. ' + d.reply || '');
            })
            .catch(() => { camReadout.textContent = 'Vision request failed.'; });
    }

    // auto periodic look when model connected
    function maybeAutoLook() {
        if (!camEnabled || !llmConnected) return;
        if (Math.random() > 0.35) return;
        const b64 = captureFrame();
        fetch('/api/vision', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ image: b64, prompt: "Very briefly, in one sentence, say what's going on in the camera feed." }) })
            .then(r => r.json()).then(d => { camReadout.textContent = d.reply || ''; camReadout.style.display = 'block'; })
            .catch(() => {});
    }

    // ---------- Status (aware of browser brain) ----------
    function applyStatus(s) {
        llmConnected = !!s.llm_connected;
        const browserReady = !!(window.QuasarBrowserLLM && window.QuasarBrowserLLM.ready);
        // If either server LLM or browser LLM is ready, brain is ON
        const brainOn = llmConnected || browserReady || s.online !== false;
        dBrain.classList.toggle('on', brainOn);
        dBrain.classList.toggle('warn', !brainOn);
        if (browserReady) { dBrain.classList.add('on'); dBrain.classList.remove('warn'); dBrain.title = 'Browser AI ready (on-device)'; }
        else if (llmConnected) { dBrain.title = 'Server AI connected'; }
        else { dBrain.title = 'Server offline - browser AI loading...'; }
    }
    // Poll for browser brain becoming ready
    setInterval(()=>{ if(window.QuasarBrowserLLM && window.QuasarBrowserLLM.ready) applyStatus({online:true, llm_connected:false}); }, 2000);
    function renderStatus() {
        fetch('/api/status').then(r => r.json()).then(applyStatus).catch(() => {});
    }

    // ---------- Wire up ----------
    sendBtn.onclick = () => send(inputEl.value);
    inputEl.addEventListener('keydown', e => { if (e.key === 'Enter') send(inputEl.value); });
    micBtn.onclick = startListening;
    camBtn.onclick = toggleCamera;
    lookBtn.onclick = look;
    document.querySelectorAll('.chip').forEach(c => c.onclick = () => send(c.textContent));

    // Phone notice: from another device, mic + camera need HTTPS (browsers block them on plain HTTP).
    const _localHosts = ['localhost', '127.0.0.1', '::1', '0.0.0.0'];
    const _isSecure = location.protocol === 'https:' || _localHosts.includes(location.hostname);
    const _srAvail = !!(window.SpeechRecognition || window.webkitSpeechRecognition);
    if (!_isSecure) {
        let el = document.getElementById('phone-note') || document.body.appendChild(Object.assign(document.createElement('div'), { id: 'phone-note' }));
        el.textContent = '📱 Voice & camera need HTTPS from another device — chat works fine.';
        el.classList.add('show');
    } else if (!_srAvail) {
        let el = document.getElementById('phone-note') || document.body.appendChild(Object.assign(document.createElement('div'), { id: 'phone-note' }));
        el.textContent = '📱 Voice input needs Chrome or Edge — chat works fine.';
        el.classList.add('show');
    }

    // Memory usage monitor
    function pollMem() {
        const el = $('mem-stat'), v = $('mem-val');
        fetch('/api/memory').then(r => r.json()).then(d => {
            el.style.display = 'flex';
            v.textContent = d.rss_mb ? d.rss_mb + 'MB' : '--';
            el.style.borderColor = d.rss_mb > 350 ? 'rgba(255,61,112,0.6)' : '';
            el.style.color = d.rss_mb > 350 ? '#ff3df0' : '';
        }).catch(() => {});
    }
    setInterval(pollMem, 10000);

    setInterval(() => { if (ws && ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify({ text: '__status__' })); }, 20000);
    setInterval(maybeAutoLook, 15000);

    // start wake-word engine after a small delay so the UI can settle
    setTimeout(() => { startWakeLoop(); }, 800);
    wakeBtn.classList.add('active');
    connect();
})();