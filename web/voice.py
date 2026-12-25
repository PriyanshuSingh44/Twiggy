"""One microphone tap captures one chat turn. No audio is uploaded to Twiggy."""

import streamlit as st

_composer = st.components.v2.component(
    "twiggy_composer",
    html="""
    <div class="bar">
      <textarea rows="1" maxlength="600" aria-label="Message Genie"></textarea>
      <button type="button" class="mic" aria-label="Speak" aria-pressed="false">
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor"
             stroke-width="2" stroke-linecap="round" aria-hidden="true">
          <rect x="9" y="2" width="6" height="13" rx="3"/>
          <path d="M5 10v2a7 7 0 0 0 14 0v-2M12 19v3M9 22h6"/>
        </svg>
      </button>
      <button type="button" class="send" aria-label="Send message" title="Send message">
        <svg width="21" height="21" viewBox="0 0 24 24" fill="none" stroke="currentColor"
             stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
          <path d="M12 20V4M5 11l7-7 7 7"/>
        </svg>
      </button>
    </div>
    <div role="status" aria-live="polite"></div>
    """,
    css="""
    .bar {display:flex; align-items:flex-end; gap:5px; padding:9px;
          background:var(--st-secondary-background-color); border:1px solid #99876b70;
          border-radius:24px}
    .bar:focus-within {border-color:#bf4b26; box-shadow:0 0 0 2px #bf4b261a}
    textarea {flex:1; min-width:0; resize:none; border:none; outline:none; background:none;
              color:var(--st-text-color);font:inherit; font-size:16px; line-height:24px;
              padding:8px 6px; max-height:160px; box-sizing:border-box}
    button {display:grid; place-items:center; cursor:pointer; color:var(--st-text-color);
            background:transparent; border:none; border-radius:50%; width:40px; height:40px}
    button:hover {background:#99876b28}
    .send, button[aria-pressed=true] {background:#b43c17;color:white}
    button:disabled {opacity:.4; cursor:default}
    [role=status]:not(:empty) {font-size:14px; padding:5px 10px; overflow-wrap:anywhere}
    """,
    js="""
    export default function(component) {
      const {parentElement, setTriggerValue, data} = component
      const button = parentElement.querySelector('.mic')
      const send = parentElement.querySelector('.send')
      const input = parentElement.querySelector('textarea')
      input.placeholder = data.hint
      const status = parentElement.querySelector('[role=status]')
      const Speech = window.SpeechRecognition || window.webkitSpeechRecognition
      const reset = () => {
        const active = button.recognizer
        button.recognizer = null
        if (active) active.abort()
        button.setAttribute('aria-label', 'Speak')
        button.setAttribute('aria-pressed', 'false')
      }
      reset()
      button.disabled = !Speech || !window.isSecureContext || data.busy
      button.title = !window.isSecureContext ? 'Use HTTPS or localhost for the mic.'
        : !Speech ? 'Voice unavailable here. Try Chrome.'
        : 'Speak • Your browser may send audio to its speech service.'
      status.textContent = ''
      input.disabled = data.busy
      const update = () => {
        input.style.height = 'auto'
        input.style.height = Math.max(40, input.scrollHeight) + 'px'
        send.disabled = input.disabled || !input.value.trim()
      }
      const submit = (text, voice) => {
        if (!text || input.disabled) return
        reset()
        input.value = ''
        input.disabled = button.disabled = send.disabled = true
        setTriggerValue('submitted', {text, voice, id: crypto.randomUUID()})
      }
      input.oninput = update
      send.onclick = () => submit(input.value.trim(), false)
      input.onkeydown = e => {
        if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) {
          e.preventDefault()
          send.click()
        }
        if (e.key === 'Escape') { reset(); status.textContent = '' }
      }
      update()
      button.onclick = () => {
        if (button.recognizer) {
          reset()
          status.textContent = 'Cancelled. Tap Speak to try again.'
          return
        }
        const recognition = new Speech()
        button.recognizer = recognition
        button.setAttribute('aria-label', 'Cancel listening')
        button.setAttribute('aria-pressed', 'true')
        status.textContent = 'Listening…'
        recognition.lang = 'en-IN'
        recognition.continuous = false
        recognition.interimResults = true
        const finish = message => {
          if (button.recognizer !== recognition) return
          reset()
          status.textContent = message
        }
        recognition.onresult = event => {
          if (button.recognizer !== recognition) return
          const results = Array.from(event.results)
          const text = results.map(item => item[0].transcript).join(' ').trim()
          status.textContent = text
          if (!text || !results.every(item => item.isFinal)) return
          if (text.length > 600) return finish('Please try a shorter message.')
          finish(text)
          if (input.value.trim()) {
            const combined = input.value.trim() + ' ' + text
            if (combined.length > 600) { status.textContent = 'Please shorten your draft.'; return }
            input.value = combined
            status.textContent = ''
            update()
            input.focus()
          } else submit(text, true)
        }
        recognition.onerror = event => finish(({
          'not-allowed': 'Allow microphone access in site settings, then try again.',
          'audio-capture': 'Check your microphone connection and try again.',
          'network': 'Speech service unavailable. Check your connection or type instead.',
          'no-speech': 'No speech heard. Tap Speak to try again.'
        })[event.error] || 'Could not hear that. Try again or type instead.')
        recognition.onend = () => finish('No speech heard. Tap Speak to try again.')
        try { recognition.start() } catch { finish('Microphone unavailable. Try typing instead.') }
      }
      return reset
    }
    """,
)


def composer(hint: str, busy: bool = False) -> tuple[str, bool]:
    event = _composer(
        key="composer",
        data=dict(hint=hint, busy=busy, acknowledged=st.session_state.get("last_message_id")),
        on_submitted_change=lambda: None,
    ).submitted
    if not event or busy or event["id"] == st.session_state.get("last_message_id"):
        return "", False
    st.session_state.last_message_id = event["id"]
    return event["text"], event["voice"]
