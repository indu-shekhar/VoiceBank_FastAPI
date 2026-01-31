# VoiceBank Frontend

A modern, voice-based banking application frontend for testing the VoiceBank API endpoints.

## Features

- **Voice Registration**: Register with voice and face biometrics
- **Biometric Login**: Authenticate using voice and face verification
- **Voice Commands**: Control your banking with natural speech
  - "Check my balance"
  - "Transfer 100 to john_doe"
  - "Show my transactions"
- **OTP Verification**: Voice-based one-time password verification
- **Transfer Money**: Send money to other users
- **Transaction History**: View recent transactions

## Quick Start

### 1. Start Backend Services

Make sure all backend services are running first:

```bash
# From the VBank-updates/services directory
cd services
./scripts/start-all.sh

# Or start services individually:
# Start infrastructure (MongoDB, Redis, RabbitMQ)
./scripts/start-infra.sh

# Start each service in separate terminals
cd voice-auth-service && conda activate voice-auth && python main.py
cd face-auth-service && conda activate face-auth && python main.py
cd banking-service && conda activate banking && python main.py
```

**Default Ports:**
- Banking Service: `http://localhost:8003`
- Voice Auth Service: `http://localhost:8001`
- Face Auth Service: `http://localhost:8002`

### 2. Start Frontend Server

**Option A: Python HTTP Server**
```bash
cd frontend
python server.py
```

**Option B: Using npx**
```bash
cd frontend
npx serve -l 5500
```

**Option C: VS Code Live Server**
- Install the "Live Server" extension in VS Code
- Right-click on `index.html` → "Open with Live Server"

### 3. Open the Application

Navigate to: **http://localhost:5500**

## Usage Guide

### Registration

1. Click "Get Started" or navigate to "Register"
2. Enter your email and a unique user ID (used for transfers)
3. **Voice Enrollment**:
   - Click "Start Recording"
   - Say: *"Hello, this is my voice for VoiceBank authentication"*
   - Click "Stop Recording"
4. **Face Enrollment**:
   - Click "Start Camera"
   - Position your face in the circle guide
   - Click "Capture Photo"
5. Click "Register" to complete

### Login

1. Navigate to "Login"
2. Enter your registered email
3. Record your voice (same phrase as registration)
4. Capture your face photo
5. Click "Sign In"

### Voice Banking Commands

After logging in, use the voice command feature:

| Say This | Action |
|----------|--------|
| "Check my balance" | Shows current account balance |
| "What's my balance?" | Shows current account balance |
| "Transfer 50 to john_doe" | Transfers $50 to user john_doe |
| "Send 100 dollars to alice" | Transfers $100 to user alice |
| "Show my transactions" | Displays recent transactions |
| "Get last transactions" | Displays recent transactions |

### OTP Verification

1. Click "Verify OTP" in Quick Actions
2. Click "Generate OTP" to get a phrase
3. Record yourself saying the displayed phrase
4. Click "Verify OTP" to complete verification

## API Endpoints Tested

This frontend tests the following API endpoints:

### Authentication
- `POST /api/v1/auth/register` - User registration with biometrics
- `POST /api/v1/auth/login` - Biometric authentication

### Banking Operations
- `GET /api/v1/banking/balance` - Get account balance
- `POST /api/v1/banking/transfer` - Transfer money
- `GET /api/v1/banking/transactions` - Get transaction history

### Voice & OTP
- `POST /api/v1/banking/voice-command` - Process voice commands
- `GET /api/v1/banking/otp/generate` - Generate OTP
- `POST /api/v1/banking/otp/verify` - Verify OTP with voice

## Configuration

Edit `app.js` to change API endpoints:

```javascript
const CONFIG = {
    API_BASE_URL: 'http://localhost:8003',     // Banking Service
    VOICE_SERVICE_URL: 'http://localhost:8001', // Voice Auth Service
    FACE_SERVICE_URL: 'http://localhost:8002',  // Face Auth Service
    RECORDING_MAX_DURATION: 10000, // 10 seconds
    RECORDING_MIN_DURATION: 2000,  // 2 seconds
};
```

## Browser Requirements

- **Chrome/Edge** (recommended): Full support for MediaRecorder API
- **Firefox**: Supported
- **Safari**: May require enabling media permissions

### Permissions Required
- Microphone access (for voice recording)
- Camera access (for face capture)

## Troubleshooting

### "Network error" or API calls failing
- Ensure all backend services are running
- Check browser console for CORS errors
- Verify ports match your backend configuration

### "Failed to access microphone/camera"
- Grant browser permissions when prompted
- Ensure no other app is using the devices
- Try refreshing the page

### Voice/Face verification failing
- Ensure good lighting for face capture
- Speak clearly near the microphone
- Use the same phrase as during registration
- Make sure audio recording is at least 2 seconds

### OTP Verification Issues
- Speak the OTP phrase clearly
- Complete verification before the timer expires
- Generate a new OTP if it expires

## File Structure

```
frontend/
├── index.html     # Main HTML file
├── styles.css     # Styling
├── app.js         # Application logic
├── server.py      # Python HTTP server
└── README.md      # This file
```

## Development

To modify the frontend:

1. Edit HTML structure in `index.html`
2. Update styles in `styles.css`
3. Modify functionality in `app.js`

The frontend uses vanilla JavaScript with no build process required.
