# Prepwise live interview monitoring

The assigned-interview monitor uses a self-hosted LiveKit SFU for opt-in, camera-only video. Interview status, transcripts, and advisory AI notes continue to use the LMS. Video is not recorded by this application.

## Local development

1. Download the LiveKit server binary for your OS and run `livekit-server --dev`. The official development server uses the test-only credentials `devkey` / `secret`.
2. In the local `.env`, set:

   ```dotenv
   DEBUG=True
   LIVEKIT_URL=ws://127.0.0.1:7880
   LIVEKIT_API_KEY=devkey
   LIVEKIT_API_SECRET=secret
   ```

3. Install dependencies and build the browser client:

   ```powershell
   pip install -r requirements.txt
   npm ci
   npm run build:livekit
   python manage.py migrate
   ```

4. Start Django and open an assigned interview's **Live monitor** page.

`127.0.0.1` only works when the LMS and LiveKit are reached from the same computer. It is not a usable media URL for students connecting from other devices.

## Production

Use a public LiveKit endpoint reachable by all student browsers, a trusted TLS certificate and `wss://` URL, production API credentials from a secret manager, and the required UDP media ports. Configure TURN/TLS for restrictive networks. LiveKit's [self-hosting deployment guide](https://docs.livekit.io/transport/self-hosting/deployment/) covers networking, TLS, TURN, and scaling. Do not expose the development server or its test credentials publicly.

Set `LIVEKIT_URL`, `LIVEKIT_API_KEY`, and `LIVEKIT_API_SECRET` together in Django's deployment environment. The API key and secret stay server-side; Django issues short-lived, assignment-scoped tokens. Student tokens can publish camera video only and cannot subscribe. Monitor tokens can subscribe but cannot publish.

Students must check the camera-sharing consent box and turn on the camera. They can stop sharing at any time. Camera audio is not published. AI follow-up notes are generated from interview text, are advisory, and do not determine scores, misconduct, or hiring decisions. Groq must be configured for the existing AI interview flow and these notes.
