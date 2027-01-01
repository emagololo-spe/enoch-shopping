# ETG AI Voice Interface

**Implementation status:** Browser-side voice controls added on `feature/etg-ai-assistants`; automated tests authored but not executed.  
**Default posture:** User initiated, optional, no automatic microphone capture, no automatic message submission.

## What is included

- Voice-to-text input in the existing authenticated ETG AI conversation workspace.
- Explicit microphone start button; recognition stops after one utterance.
- Transcript is inserted into the existing message field for user review. It is never submitted automatically.
- Read-aloud buttons on assistant messages using the device/browser speech synthesis engine.
- Stop button cancels active recognition and speech output.
- Language selection includes English (Uganda), English (US), Luganda, Kiswahili, French and Arabic. Actual language availability and quality depend on the browser and installed speech services.
- Device voice selection and speech rate control where browser speech synthesis is available.
- Accessible labels and a live status message for recognition, permission and playback feedback.
- Graceful fallback when speech recognition or speech synthesis is unsupported.
- Voice controls are only rendered inside a user's own authenticated conversation; they reuse the existing conversation/message and consent flow.

## Architecture and data handling

The feature uses the browser Web Speech APIs (`SpeechRecognition` / `webkitSpeechRecognition` and `speechSynthesis`). It does not introduce a server-side audio endpoint, audio storage, voiceprint, biometric profile, new database model, migration, provider credential or background worker.

Speech recognition implementations vary. Some browsers or devices may send audio to a browser/platform speech service for recognition. The UI discloses this and microphone access starts only after the user presses **Speak**. ETG's application does not receive or persist a raw microphone recording through this feature. Browser speech synthesis reads the already-rendered assistant text locally through the device/browser speech service where supported.

The selected transcript is ordinary user text. It is subject to the existing 8,000-character limit, login, conversation ownership, message rate limit and external AI data-consent requirement. The voice feature does not grant additional permissions.

## Security boundaries

- Voice is not identity verification, voice biometrics, MFA or an approval mechanism.
- Spoken commands do not bypass authentication, tenant/product isolation, owner checks, MFA/re-authentication, policy gates or human approval.
- Voice transcripts do not invoke tools directly. They are only inserted into the normal text composer.
- High-impact requests (payments, payouts, loans, beneficiary changes, production data/deployment, account access, HR decisions, public publishing, broadcasting and ad spend) remain subject to existing approval requirements; this voice interface does not implement or weaken those workflows.
- No always-on listening, wake word, background recording or automatic playback is enabled.
- Stop cancels active speech recognition and speech synthesis; navigating away also attempts to stop them.

## Browser and language compatibility

Use a current browser on HTTPS (or localhost for development), grant microphone permission only when prompted, and confirm the browser/device supports speech recognition. Recognition support, accent quality, language tags and available voices differ by browser, operating system and region. Luganda and other language choices are requests to the browser engine, not a guarantee that a matching speech model or voice is installed. If voice typing is unavailable, use the existing text box. If read-aloud is unavailable, assistant text remains visible.

## Local verification

Run the existing AI tests plus the new voice UI tests in Codespaces:

```bash
python manage.py test ai_assistant.test_voice_interface ai_assistant.test_assistant_registry ai_assistant.test_governance ai_assistant.test_orchestration ai_assistant.tests
```

Also run:

```bash
python manage.py check
```

Manually verify in a supported browser:
1. Sign in and open an owned AI conversation.
2. Confirm microphone permission is requested only after pressing **Speak**.
3. Speak a harmless test phrase; verify it appears in the composer and is not submitted.
4. Edit or clear the transcript, then submit through the existing Save message button.
5. Use Read aloud on an assistant message and confirm Stop cancels playback.
6. Test browser denial, unsupported recognition, no microphone, network/service errors and mobile layout.
7. Verify external AI processing remains blocked until the user's existing explicit data-use consent is active.

## Not yet provided / release gates

- No dedicated ETG speech backend, streaming duplex voice conversation, server-side transcription, audio upload, custom voice cloning, or guaranteed Ugandan-language model.
- No verified provider-specific voice service, data-processing agreement, latency/cost controls or production monitoring.
- No tests have been run in this editing environment and no browser/device matrix has been certified.
- This code has not been merged or deployed. Keep the feature disabled operationally until the branch tests, browser checks, privacy review and owner approval are complete.
