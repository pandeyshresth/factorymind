# FactoryMind technician app (Flutter)

Screens: **Ask** (copilot chat + voice input + citations) · **Report** (incident → agent draft) · **Work orders** (start / mark done after supervisor approval).

> Note: this code was written without the Flutter SDK available, so it has **not been compiled yet**. The first `flutter analyze` run may show small fixes needed.

## Setup
```bash
cd mobile
flutter create . --project-name factorymind_mobile --platforms=android,ios   # generates android/ ios/ folders; keeps lib/
flutter pub get
flutter analyze
```

### Permissions (for voice input)
**Android**: in `android/app/src/main/AndroidManifest.xml`, add inside `<manifest>`:
```xml
<uses-permission android:name="android.permission.RECORD_AUDIO"/>
<uses-permission android:name="android.permission.INTERNET"/>
<queries><intent><action android:name="android.speech.RecognitionService"/></intent></queries>
```
Because a local dev API uses http, add `android:usesCleartextTraffic="true"` to the `<application>` tag (dev only).

**iOS**: add `NSMicrophoneUsageDescription` and `NSSpeechRecognitionUsageDescription` to `ios/Runner/Info.plist`.

## Run
```bash
# Android emulator (host = 10.0.2.2)
flutter run
# Real phone on the same Wi-Fi: use your laptop's IP
flutter run --dart-define=API_URL=http://192.168.1.20:8000
```
Login: `tech@factorymind.local` / `Tech@12345`

## Upgrade ideas
- Server-side Whisper: a `POST /chat/voice` endpoint (audio → transcript → same RAG pipeline), better for mixed-language speech
- Photo diagnosis: image → vision LLM → fault description → RAG
- Offline queue: save incidents when the network drops and sync later
