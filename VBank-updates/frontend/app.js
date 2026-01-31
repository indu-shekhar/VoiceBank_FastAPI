/**
 * VoiceBank - Voice-Based Banking Application
 * Frontend JavaScript
 */

// ===== Configuration =====
const CONFIG = {
    API_BASE_URL: 'http://localhost:8003',  // Banking Service
    VOICE_SERVICE_URL: 'http://localhost:8001',  // Voice Auth Service
    FACE_SERVICE_URL: 'http://localhost:8002',   // Face Auth Service
    RECORDING_MAX_DURATION: 10000, // 10 seconds max recording
    RECORDING_MIN_DURATION: 2000,  // 2 seconds minimum
};

// ===== State Management =====
const state = {
    isAuthenticated: false,
    accessToken: null,
    user: {
        email: null,
        userId: null,
        balance: 0
    },
    recording: {
        mediaRecorder: null,
        audioChunks: [],
        stream: null,
        isRecording: false,
        startTime: null,
        timerInterval: null
    },
    camera: {
        stream: null,
        isActive: false
    },
    otp: {
        text: null,
        timerInterval: null,
        expiresAt: null
    }
};

// ===== Audio Blobs Storage =====
const audioBlobs = {
    register: null,
    login: null,
    otp: null,
    command: null,
    transferOtp: null
};

// ===== Image Blobs Storage =====
const imageBlobs = {
    register: null,
    login: null
};

// ===== Secure Transfer State =====
state.secureTransfer = {
    transactionToken: null,
    recipientId: null,
    amount: null,
    otpText: null,
    expiresAt: null,
    timerInterval: null
};

// ===== Initialization =====
document.addEventListener('DOMContentLoaded', () => {
    initializeApp();
});

function initializeApp() {
    // Check for existing session
    checkSession();
    
    // Setup navigation
    setupNavigation();
    
    // Setup forms
    setupRegisterForm();
    setupLoginForm();
    setupTransferForm();
    setupOTPForm();
    setupVoiceCommand();
    
    // Setup all recording buttons
    setupRecordingButtons();
    
    // Setup camera buttons
    setupCameraButtons();
}

// ===== Session Management =====
function checkSession() {
    const token = localStorage.getItem('voicebank_token');
    const userData = localStorage.getItem('voicebank_user');
    
    if (token && userData) {
        try {
            state.accessToken = token;
            state.user = JSON.parse(userData);
            state.isAuthenticated = true;
            updateUIForAuth();
            showPage('dashboard');
            loadDashboardData();
        } catch (e) {
            clearSession();
        }
    }
}

function saveSession(token, user) {
    localStorage.setItem('voicebank_token', token);
    localStorage.setItem('voicebank_user', JSON.stringify(user));
    state.accessToken = token;
    state.user = user;
    state.isAuthenticated = true;
}

function clearSession() {
    localStorage.removeItem('voicebank_token');
    localStorage.removeItem('voicebank_user');
    state.accessToken = null;
    state.user = { email: null, userId: null, balance: 0 };
    state.isAuthenticated = false;
}

function updateUIForAuth() {
    const dashboardLink = document.getElementById('dashboardLink');
    const logoutBtn = document.getElementById('logoutBtn');
    
    if (state.isAuthenticated) {
        dashboardLink.style.display = 'block';
        logoutBtn.style.display = 'block';
        
        document.getElementById('userEmail').textContent = state.user.email;
        document.getElementById('userIdDisplay').textContent = state.user.userId;
        document.getElementById('balanceDisplay').textContent = formatCurrency(state.user.balance);
    } else {
        dashboardLink.style.display = 'none';
        logoutBtn.style.display = 'none';
    }
}

// ===== Navigation =====
function setupNavigation() {
    const navLinks = document.querySelectorAll('.nav-link');
    
    navLinks.forEach(link => {
        link.addEventListener('click', (e) => {
            e.preventDefault();
            const page = link.dataset.page;
            showPage(page);
        });
    });
    
    document.getElementById('logoutBtn').addEventListener('click', logout);
}

function showPage(pageName) {
    // Check auth for protected pages
    if (pageName === 'dashboard' && !state.isAuthenticated) {
        showToast('Please login first', 'error');
        pageName = 'login';
    }
    
    // Hide all pages
    document.querySelectorAll('.page').forEach(page => {
        page.classList.remove('active');
    });
    
    // Show requested page
    const targetPage = document.getElementById(`${pageName}Page`);
    if (targetPage) {
        targetPage.classList.add('active');
    }
    
    // Update nav links
    document.querySelectorAll('.nav-link').forEach(link => {
        link.classList.remove('active');
        if (link.dataset.page === pageName) {
            link.classList.add('active');
        }
    });
    
    // Stop any active camera/recording when leaving page
    stopAllMedia();
}

function logout() {
    clearSession();
    updateUIForAuth();
    showToast('Logged out successfully', 'success');
    showPage('home');
}

// ===== Recording Functions =====
function setupRecordingButtons() {
    // Register page recording
    setupRecordButton('regRecordBtn', 'regVoiceWaveform', 'regRecordTimer', 'regAudioPreview', 'register', updateRegisterFormState);
    
    // Login page recording
    setupRecordButton('loginRecordBtn', 'loginVoiceWaveform', 'loginRecordTimer', 'loginAudioPreview', 'login', updateLoginFormState);
    
    // OTP recording
    setupRecordButton('otpRecordBtn', 'otpWaveform', null, 'otpAudioPreview', 'otp', updateOTPFormState);
    
    // Voice command recording
    setupVoiceCommandButton();
}

function setupRecordButton(buttonId, waveformId, timerId, previewId, blobKey, onCompleteCallback) {
    const button = document.getElementById(buttonId);
    const waveform = document.getElementById(waveformId);
    const timer = timerId ? document.getElementById(timerId) : null;
    const preview = document.getElementById(previewId);
    
    if (!button) return;
    
    button.addEventListener('click', async () => {
        if (button.dataset.recording === 'true') {
            // Stop recording
            stopRecording(button, waveform, timer, preview, blobKey, onCompleteCallback);
        } else {
            // Start recording
            await startRecording(button, waveform, timer, blobKey);
        }
    });
}

async function startRecording(button, waveform, timer, blobKey) {
    try {
        const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        
        state.recording.stream = stream;
        state.recording.audioChunks = [];
        state.recording.mediaRecorder = new MediaRecorder(stream, {
            mimeType: 'audio/webm;codecs=opus'
        });
        
        state.recording.mediaRecorder.ondataavailable = (event) => {
            if (event.data.size > 0) {
                state.recording.audioChunks.push(event.data);
            }
        };
        
        state.recording.mediaRecorder.start(100); // Collect data every 100ms
        state.recording.isRecording = true;
        state.recording.startTime = Date.now();
        
        // Update UI
        button.dataset.recording = 'true';
        button.querySelector('span').textContent = 'Recording...';
        waveform.classList.add('active');
        
        // Start timer
        if (timer) {
            state.recording.timerInterval = setInterval(() => {
                const elapsed = Date.now() - state.recording.startTime;
                timer.textContent = formatTime(elapsed);
            }, 100);
        }
        
        // Auto-stop after max duration
        setTimeout(() => {
            if (state.recording.isRecording) {
                button.click(); // Trigger stop
            }
        }, CONFIG.RECORDING_MAX_DURATION);
        
    } catch (error) {
        console.error('Error starting recording:', error);
        showToast('Failed to access microphone. Please grant permission.', 'error');
    }
}

function stopRecording(button, waveform, timer, preview, blobKey, onCompleteCallback) {
    if (!state.recording.mediaRecorder) return;
    
    state.recording.mediaRecorder.stop();
    state.recording.isRecording = false;
    
    // Stop timer
    if (state.recording.timerInterval) {
        clearInterval(state.recording.timerInterval);
        state.recording.timerInterval = null;
    }
    
    // Stop media stream
    if (state.recording.stream) {
        state.recording.stream.getTracks().forEach(track => track.stop());
        state.recording.stream = null;
    }
    
    // Update UI
    button.dataset.recording = 'false';
    button.querySelector('span').textContent = 'Re-record';
    waveform.classList.remove('active');
    
    // Create blob after a short delay
    setTimeout(() => {
        const audioBlob = new Blob(state.recording.audioChunks, { type: 'audio/webm' });
        audioBlobs[blobKey] = audioBlob;
        
        // Show preview
        if (preview) {
            preview.src = URL.createObjectURL(audioBlob);
            preview.style.display = 'block';
        }
        
        // Callback
        if (onCompleteCallback) {
            onCompleteCallback();
        }
    }, 100);
}

function setupVoiceCommandButton() {
    const button = document.getElementById('voiceCommandBtn');
    const waveform = document.getElementById('commandWaveform');
    
    if (!button) return;
    
    let isRecording = false;
    
    button.addEventListener('mousedown', async () => {
        if (!state.isAuthenticated) return;
        
        try {
            const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
            
            state.recording.stream = stream;
            state.recording.audioChunks = [];
            state.recording.mediaRecorder = new MediaRecorder(stream, {
                mimeType: 'audio/webm;codecs=opus'
            });
            
            state.recording.mediaRecorder.ondataavailable = (event) => {
                if (event.data.size > 0) {
                    state.recording.audioChunks.push(event.data);
                }
            };
            
            state.recording.mediaRecorder.start(100);
            isRecording = true;
            
            button.dataset.recording = 'true';
            button.querySelector('span').textContent = 'Listening...';
            waveform.classList.add('active');
            
        } catch (error) {
            console.error('Error:', error);
            showToast('Failed to access microphone', 'error');
        }
    });
    
    button.addEventListener('mouseup', () => finishVoiceCommand());
    button.addEventListener('mouseleave', () => {
        if (isRecording) finishVoiceCommand();
    });
    
    async function finishVoiceCommand() {
        if (!isRecording) return;
        isRecording = false;
        
        state.recording.mediaRecorder.stop();
        
        if (state.recording.stream) {
            state.recording.stream.getTracks().forEach(track => track.stop());
        }
        
        button.dataset.recording = 'false';
        button.querySelector('span').textContent = 'Hold to Speak';
        waveform.classList.remove('active');
        
        // Process the command
        setTimeout(async () => {
            const audioBlob = new Blob(state.recording.audioChunks, { type: 'audio/webm' });
            await processVoiceCommand(audioBlob);
        }, 100);
    }
}

// ===== Camera Functions =====
function setupCameraButtons() {
    // Register camera
    setupCamera('regStartCamera', 'regCaptureBtn', 'regRetakeBtn', 'regVideo', 'regCanvas', 'regCapturedPhoto', 'regCameraOverlay', 'register', updateRegisterFormState);
    
    // Login camera
    setupCamera('loginStartCamera', 'loginCaptureBtn', 'loginRetakeBtn', 'loginVideo', 'loginCanvas', 'loginCapturedPhoto', 'loginCameraOverlay', 'login', updateLoginFormState);
}

function setupCamera(startBtnId, captureBtnId, retakeBtnId, videoId, canvasId, photoId, overlayId, blobKey, onCompleteCallback) {
    const startBtn = document.getElementById(startBtnId);
    const captureBtn = document.getElementById(captureBtnId);
    const retakeBtn = document.getElementById(retakeBtnId);
    const video = document.getElementById(videoId);
    const canvas = document.getElementById(canvasId);
    const photo = document.getElementById(photoId);
    const overlay = document.getElementById(overlayId);
    
    if (!startBtn) return;
    
    startBtn.addEventListener('click', async () => {
        try {
            const stream = await navigator.mediaDevices.getUserMedia({ 
                video: { facingMode: 'user', width: 640, height: 480 }
            });
            
            video.srcObject = stream;
            state.camera.stream = stream;
            state.camera.isActive = true;
            
            video.style.display = 'block';
            photo.style.display = 'none';
            overlay.style.display = 'flex';
            
            startBtn.disabled = true;
            captureBtn.disabled = false;
            retakeBtn.style.display = 'none';
            
        } catch (error) {
            console.error('Camera error:', error);
            showToast('Failed to access camera. Please grant permission.', 'error');
        }
    });
    
    captureBtn.addEventListener('click', () => {
        const ctx = canvas.getContext('2d');
        canvas.width = video.videoWidth;
        canvas.height = video.videoHeight;
        ctx.drawImage(video, 0, 0);
        
        // Stop camera
        if (state.camera.stream) {
            state.camera.stream.getTracks().forEach(track => track.stop());
            state.camera.stream = null;
            state.camera.isActive = false;
        }
        
        // Show captured photo
        canvas.toBlob((blob) => {
            imageBlobs[blobKey] = blob;
            photo.src = URL.createObjectURL(blob);
            photo.style.display = 'block';
            video.style.display = 'none';
            overlay.style.display = 'none';
            
            captureBtn.disabled = true;
            retakeBtn.style.display = 'inline-flex';
            startBtn.disabled = false;
            
            if (onCompleteCallback) {
                onCompleteCallback();
            }
        }, 'image/jpeg', 0.9);
    });
    
    retakeBtn.addEventListener('click', () => {
        imageBlobs[blobKey] = null;
        photo.style.display = 'none';
        retakeBtn.style.display = 'none';
        startBtn.disabled = false;
        
        if (onCompleteCallback) {
            onCompleteCallback();
        }
    });
}

function stopAllMedia() {
    // Stop recording
    if (state.recording.mediaRecorder && state.recording.isRecording) {
        state.recording.mediaRecorder.stop();
        state.recording.isRecording = false;
    }
    
    if (state.recording.stream) {
        state.recording.stream.getTracks().forEach(track => track.stop());
        state.recording.stream = null;
    }
    
    if (state.recording.timerInterval) {
        clearInterval(state.recording.timerInterval);
        state.recording.timerInterval = null;
    }
    
    // Stop camera
    if (state.camera.stream) {
        state.camera.stream.getTracks().forEach(track => track.stop());
        state.camera.stream = null;
        state.camera.isActive = false;
    }
}

// ===== Registration =====
function setupRegisterForm() {
    const form = document.getElementById('registerForm');
    
    form.addEventListener('submit', async (e) => {
        e.preventDefault();
        await handleRegistration();
    });
}

function updateRegisterFormState() {
    const email = document.getElementById('regEmail').value;
    const userId = document.getElementById('regUserId').value;
    const hasAudio = audioBlobs.register !== null;
    const hasPhoto = imageBlobs.register !== null;
    
    const submitBtn = document.getElementById('regSubmitBtn');
    submitBtn.disabled = !(email && userId && hasAudio && hasPhoto);
}

// Add input event listeners for register form
document.getElementById('regEmail')?.addEventListener('input', updateRegisterFormState);
document.getElementById('regUserId')?.addEventListener('input', updateRegisterFormState);

async function handleRegistration() {
    const email = document.getElementById('regEmail').value;
    const userId = document.getElementById('regUserId').value;
    
    if (!audioBlobs.register || !imageBlobs.register) {
        showStatus('regStatus', 'Please record voice and capture photo', 'error');
        return;
    }
    
    showLoading('Registering your biometrics...');
    
    try {
        const formData = new FormData();
        formData.append('email', email);
        formData.append('user_id', userId);
        formData.append('audio', audioBlobs.register, 'voice.webm');
        formData.append('face_image', imageBlobs.register, 'face.jpg');
        
        const response = await fetch(`${CONFIG.API_BASE_URL}/api/v1/auth/register`, {
            method: 'POST',
            body: formData
        });
        
        const data = await response.json();
        
        if (response.ok) {
            // Save session
            saveSession(data.access_token, {
                email: data.email,
                userId: data.user_id,
                balance: 10000  // Default balance
            });
            
            updateUIForAuth();
            hideLoading();
            showToast('Registration successful! Welcome to VoiceBank!', 'success');
            showPage('dashboard');
            loadDashboardData();
            
            // Clear form
            clearRegistrationForm();
        } else {
            hideLoading();
            showStatus('regStatus', data.detail || 'Registration failed', 'error');
        }
    } catch (error) {
        hideLoading();
        console.error('Registration error:', error);
        showStatus('regStatus', 'Network error. Please check if the server is running.', 'error');
    }
}

function clearRegistrationForm() {
    document.getElementById('regEmail').value = '';
    document.getElementById('regUserId').value = '';
    audioBlobs.register = null;
    imageBlobs.register = null;
    document.getElementById('regAudioPreview').style.display = 'none';
    document.getElementById('regCapturedPhoto').style.display = 'none';
    document.getElementById('regRecordBtn').querySelector('span').textContent = 'Start Recording';
    document.getElementById('regRecordTimer').textContent = '00:00';
}

// ===== Login =====
function setupLoginForm() {
    const form = document.getElementById('loginForm');
    
    form.addEventListener('submit', async (e) => {
        e.preventDefault();
        await handleLogin();
    });
}

function updateLoginFormState() {
    const email = document.getElementById('loginEmail').value;
    const hasAudio = audioBlobs.login !== null;
    const hasPhoto = imageBlobs.login !== null;
    
    const submitBtn = document.getElementById('loginSubmitBtn');
    submitBtn.disabled = !(email && hasAudio && hasPhoto);
}

document.getElementById('loginEmail')?.addEventListener('input', updateLoginFormState);

async function handleLogin() {
    const email = document.getElementById('loginEmail').value;
    
    if (!audioBlobs.login || !imageBlobs.login) {
        showStatus('loginStatus', 'Please record voice and capture photo', 'error');
        return;
    }
    
    showLoading('Verifying your identity...');
    
    try {
        const formData = new FormData();
        formData.append('email', email);
        formData.append('audio', audioBlobs.login, 'voice.webm');
        formData.append('face_image', imageBlobs.login, 'face.jpg');
        
        const response = await fetch(`${CONFIG.API_BASE_URL}/api/v1/auth/login`, {
            method: 'POST',
            body: formData
        });
        
        const data = await response.json();
        
        if (response.ok) {
            // Fetch user balance
            const balanceData = await fetchBalance(data.access_token);
            
            saveSession(data.access_token, {
                email: data.email,
                userId: data.user_id,
                balance: balanceData?.balance || 0
            });
            
            updateUIForAuth();
            hideLoading();
            showToast('Login successful! Welcome back!', 'success');
            showPage('dashboard');
            loadDashboardData();
            
            // Clear form
            clearLoginForm();
        } else {
            hideLoading();
            showStatus('loginStatus', data.detail || 'Login failed', 'error');
        }
    } catch (error) {
        hideLoading();
        console.error('Login error:', error);
        showStatus('loginStatus', 'Network error. Please check if the server is running.', 'error');
    }
}

function clearLoginForm() {
    document.getElementById('loginEmail').value = '';
    audioBlobs.login = null;
    imageBlobs.login = null;
    document.getElementById('loginAudioPreview').style.display = 'none';
    document.getElementById('loginCapturedPhoto').style.display = 'none';
    document.getElementById('loginRecordBtn').querySelector('span').textContent = 'Start Recording';
    document.getElementById('loginRecordTimer').textContent = '00:00';
}

// ===== Dashboard =====
async function loadDashboardData() {
    if (!state.isAuthenticated) return;
    
    try {
        // Fetch balance
        const balanceData = await fetchBalance();
        if (balanceData) {
            state.user.balance = balanceData.balance;
            document.getElementById('balanceDisplay').textContent = formatCurrency(balanceData.balance);
        }
        
        // Fetch transactions
        await loadTransactions();
    } catch (error) {
        console.error('Error loading dashboard:', error);
    }
}

async function fetchBalance(token = null) {
    try {
        const response = await fetch(`${CONFIG.API_BASE_URL}/api/v1/banking/balance`, {
            headers: {
                'Authorization': `Bearer ${token || state.accessToken}`
            }
        });
        
        if (response.ok) {
            return await response.json();
        }
    } catch (error) {
        console.error('Error fetching balance:', error);
    }
    return null;
}

async function loadTransactions() {
    const container = document.getElementById('transactionsList');
    
    try {
        const response = await fetch(`${CONFIG.API_BASE_URL}/api/v1/banking/transactions?limit=10`, {
            headers: {
                'Authorization': `Bearer ${state.accessToken}`
            }
        });
        
        if (response.ok) {
            const data = await response.json();
            
            if (data.transactions && data.transactions.length > 0) {
                container.innerHTML = data.transactions.map(tx => `
                    <div class="transaction-item">
                        <div class="transaction-info">
                            <div class="transaction-icon ${tx.transaction_type.toLowerCase()}">
                                <i class="fas fa-${tx.transaction_type === 'Credit' ? 'arrow-down' : 'arrow-up'}"></i>
                            </div>
                            <div class="transaction-details">
                                <h4>${tx.transaction_type === 'Credit' ? 'Received from' : 'Sent to'} ${tx.sent_to_email || 'Unknown'}</h4>
                                <p>${formatDate(tx.timestamp)}</p>
                            </div>
                        </div>
                        <span class="transaction-amount ${tx.transaction_type.toLowerCase()}">
                            ${tx.transaction_type === 'Credit' ? '+' : '-'}${formatCurrency(tx.amount)}
                        </span>
                    </div>
                `).join('');
            } else {
                container.innerHTML = '<p class="placeholder">No transactions yet</p>';
            }
        }
    } catch (error) {
        console.error('Error loading transactions:', error);
        container.innerHTML = '<p class="placeholder">Failed to load transactions</p>';
    }
}

// ===== Quick Actions =====
async function quickAction(action) {
    if (!state.isAuthenticated) return;
    
    switch (action) {
        case 'balance':
            showLoading('Checking balance...');
            const balanceData = await fetchBalance();
            hideLoading();
            if (balanceData) {
                state.user.balance = balanceData.balance;
                document.getElementById('balanceDisplay').textContent = formatCurrency(balanceData.balance);
                showToast(`Your balance is ${formatCurrency(balanceData.balance)}`, 'success');
            }
            break;
            
        case 'transactions':
            showLoading('Loading transactions...');
            await loadTransactions();
            hideLoading();
            // Scroll to transactions
            document.querySelector('.transactions-section').scrollIntoView({ behavior: 'smooth' });
            break;
    }
}

// ===== Transfer =====
function showTransferModal() {
    // Reset secure transfer state
    state.secureTransfer = {
        transactionToken: null,
        recipientId: null,
        amount: null,
        otpText: null
    };
    document.getElementById('transferStep1').style.display = 'block';
    document.getElementById('transferStep2').style.display = 'none';
    document.getElementById('transferStatus').textContent = '';
    document.getElementById('transferStatus').className = 'form-status';
    document.getElementById('transferModal').classList.add('active');
}

function closeModal(modalId) {
    document.getElementById(modalId).classList.remove('active');
    
    // If closing transfer modal with a pending transfer, cancel it
    if (modalId === 'transferModal' && state.secureTransfer?.transactionToken) {
        cancelPendingTransfer();
    }
}

async function cancelPendingTransfer() {
    try {
        await fetch(`${CONFIG.API_BASE_URL}/api/v1/banking/transfer/cancel`, {
            method: 'DELETE',
            headers: {
                'Authorization': `Bearer ${state.accessToken}`
            }
        });
        console.log('Pending transfer cancelled');
    } catch (error) {
        console.error('Failed to cancel pending transfer:', error);
    }
    // Always reset local state
    resetTransferForm();
}

function setupTransferForm() {
    const form = document.getElementById('transferForm');
    
    form.addEventListener('submit', async (e) => {
        e.preventDefault();
        await initiateSecureTransfer();
    });
    
    // Setup transfer OTP recording
    setupRecordButton('transferOtpRecordBtn', 'transferOtpWaveform', null, 'transferOtpAudioPreview', 'transferOtp', updateTransferOTPFormState);
    
    // Setup verify transfer button
    document.getElementById('verifyTransferOTPBtn')?.addEventListener('click', verifySecureTransfer);
}

function updateTransferOTPFormState() {
    const hasAudio = audioBlobs.transferOtp !== null;
    document.getElementById('verifyTransferOTPBtn').disabled = !hasAudio;
}

async function initiateSecureTransfer() {
    const recipientId = document.getElementById('recipientId').value;
    const amount = parseFloat(document.getElementById('transferAmount').value);
    
    if (!recipientId || !amount || amount <= 0) {
        showStatus('transferStatus', 'Please enter valid recipient and amount', 'error');
        return;
    }
    
    showLoading('Initiating secure transfer...');
    
    try {
        const response = await fetch(`${CONFIG.API_BASE_URL}/api/v1/banking/transfer/initiate`, {
            method: 'POST',
            headers: {
                'Authorization': `Bearer ${state.accessToken}`,
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({
                recipient_user_id: recipientId,
                amount: amount
            })
        });
        
        const data = await response.json();
        
        hideLoading();
        
        if (response.ok && data.success) {
            // Store secure transfer state
            state.secureTransfer = {
                transactionToken: data.transaction_token,
                recipientId: recipientId,
                amount: amount,
                otpText: data.otp_text,
                expiresAt: Date.now() + (data.otp_expires_in * 1000)
            };
            
            // Switch to OTP verification step
            document.getElementById('transferStep1').style.display = 'none';
            document.getElementById('transferStep2').style.display = 'block';
            document.getElementById('transferOtpTextDisplay').textContent = data.otp_text;
            document.getElementById('transferAmountConfirm').textContent = `${formatCurrency(amount)} to ${recipientId}`;
            
            // Start countdown
            startTransferOTPCountdown();
            
            showToast('Please verify with voice OTP to complete transfer', 'info');
        } else {
            showStatus('transferStatus', data.detail || data.error || 'Failed to initiate transfer', 'error');
        }
    } catch (error) {
        hideLoading();
        console.error('Transfer initiate error:', error);
        showStatus('transferStatus', 'Network error', 'error');
    }
}

function startTransferOTPCountdown() {
    const timerElement = document.getElementById('transferOtpTimer');
    
    if (state.secureTransfer.timerInterval) {
        clearInterval(state.secureTransfer.timerInterval);
    }
    
    state.secureTransfer.timerInterval = setInterval(() => {
        const remaining = Math.max(0, state.secureTransfer.expiresAt - Date.now());
        const seconds = Math.ceil(remaining / 1000);
        
        timerElement.textContent = `Expires in: ${seconds}s`;
        
        if (remaining <= 0) {
            clearInterval(state.secureTransfer.timerInterval);
            timerElement.textContent = 'OTP Expired';
            showToast('Transfer expired. Please start again.', 'error');
            closeModal('transferModal');
        }
    }, 1000);
}

async function verifySecureTransfer() {
    if (!audioBlobs.transferOtp) {
        showStatus('transferOtpStatus', 'Please record the OTP', 'error');
        return;
    }
    
    if (!state.secureTransfer.transactionToken) {
        showStatus('transferOtpStatus', 'Transfer session expired', 'error');
        return;
    }
    
    showLoading('Verifying OTP and completing transfer...');
    
    try {
        const formData = new FormData();
        formData.append('audio', audioBlobs.transferOtp, 'otp.webm');
        formData.append('transaction_token', state.secureTransfer.transactionToken);
        
        const response = await fetch(`${CONFIG.API_BASE_URL}/api/v1/banking/transfer/verify-otp`, {
            method: 'POST',
            headers: {
                'Authorization': `Bearer ${state.accessToken}`
            },
            body: formData
        });
        
        const data = await response.json();
        
        hideLoading();
        
        if (data.success) {
            // Update balance
            if (data.new_balance !== undefined) {
                state.user.balance = data.new_balance;
                document.getElementById('balanceDisplay').textContent = formatCurrency(data.new_balance);
            }
            
            closeModal('transferModal');
            showToast(`Successfully transferred ${formatCurrency(data.amount)} to ${data.recipient}`, 'success');
            
            // Refresh transactions
            await loadTransactions();
            
            // Clear form
            resetTransferForm();
        } else {
            let errorMsg = data.error || 'Transfer verification failed';
            if (!data.otp_match) {
                errorMsg = 'OTP mismatch - please speak the OTP more clearly';
            } else if (!data.voice_match) {
                errorMsg = 'Voice verification failed - your voice does not match the enrolled voiceprint';
            }
            
            // Check if retry is possible
            if (data.can_retry) {
                errorMsg += '. You can try again or regenerate a new OTP.';
                showRegenerateOTPButton();
            } else {
                // Cannot retry - need to start fresh
                errorMsg += '. Please initiate a new transfer.';
                // Reset after a delay
                setTimeout(() => {
                    closeModal('transferModal');
                    resetTransferForm();
                }, 3000);
            }
            
            showStatus('transferOtpStatus', errorMsg, 'error');
        }
    } catch (error) {
        hideLoading();
        console.error('Transfer verify error:', error);
        showStatus('transferOtpStatus', 'Network error', 'error');
    }
}

function resetTransferForm() {
    document.getElementById('recipientId').value = '';
    document.getElementById('transferAmount').value = '';
    audioBlobs.transferOtp = null;
    state.secureTransfer = {};
    document.getElementById('transferOtpAudioPreview').style.display = 'none';
    const recordBtn = document.getElementById('transferOtpRecordBtn');
    if (recordBtn) recordBtn.querySelector('span').textContent = 'Record OTP';
    // Hide regenerate button if visible
    hideRegenerateOTPButton();
}

function showRegenerateOTPButton() {
    let btn = document.getElementById('regenerateOTPBtn');
    if (!btn) {
        // Create the button if it doesn't exist
        btn = document.createElement('button');
        btn.id = 'regenerateOTPBtn';
        btn.className = 'btn btn-secondary';
        btn.innerHTML = '🔄 Get New OTP';
        btn.addEventListener('click', regenerateTransferOTP);
        
        // Insert after the verify button
        const verifyBtn = document.getElementById('verifySecureTransferBtn');
        if (verifyBtn && verifyBtn.parentNode) {
            verifyBtn.parentNode.insertBefore(btn, verifyBtn.nextSibling);
        }
    }
    btn.style.display = 'inline-block';
}

function hideRegenerateOTPButton() {
    const btn = document.getElementById('regenerateOTPBtn');
    if (btn) {
        btn.style.display = 'none';
    }
}

async function regenerateTransferOTP() {
    showLoading('Generating new OTP...');
    
    try {
        const response = await fetch(`${CONFIG.API_BASE_URL}/api/v1/banking/transfer/regenerate-otp`, {
            method: 'POST',
            headers: {
                'Authorization': `Bearer ${state.accessToken}`
            }
        });
        
        const data = await response.json();
        
        hideLoading();
        
        if (data.success) {
            // Update OTP text display
            state.secureTransfer.otpText = data.otp_text;
            state.secureTransfer.expiresAt = Date.now() + (data.expires_in * 1000);
            
            document.getElementById('transferOtpTextDisplay').textContent = data.otp_text;
            
            // Reset timer
            startTransferOTPCountdown();
            
            // Clear previous recording
            audioBlobs.transferOtp = null;
            document.getElementById('transferOtpAudioPreview').style.display = 'none';
            const recordBtn = document.getElementById('transferOtpRecordBtn');
            if (recordBtn) recordBtn.querySelector('span').textContent = 'Record OTP';
            
            // Hide regenerate button until next failure
            hideRegenerateOTPButton();
            
            showStatus('transferOtpStatus', 'New OTP generated! Please record and verify.', 'success');
            showToast('New OTP generated. Please speak the new OTP.', 'info');
        } else {
            showStatus('transferOtpStatus', data.detail || 'Failed to regenerate OTP', 'error');
        }
    } catch (error) {
        hideLoading();
        console.error('Regenerate OTP error:', error);
        showStatus('transferOtpStatus', 'Network error while regenerating OTP', 'error');
    }
}

// NOTE: All transfers now require OTP verification for security
// The unsecured /transfer endpoint has been removed from the backend

// ===== OTP Verification =====
function showOTPModal() {
    document.getElementById('otpModal').classList.add('active');
    document.getElementById('otpStep1').style.display = 'block';
    document.getElementById('otpStep2').style.display = 'none';
}

function setupOTPForm() {
    document.getElementById('generateOTPBtn')?.addEventListener('click', generateOTP);
    document.getElementById('verifyOTPBtn')?.addEventListener('click', verifyOTP);
}

function updateOTPFormState() {
    const hasAudio = audioBlobs.otp !== null;
    document.getElementById('verifyOTPBtn').disabled = !hasAudio;
}

async function generateOTP() {
    showLoading('Generating OTP...');
    
    try {
        const response = await fetch(`${CONFIG.API_BASE_URL}/api/v1/banking/otp/generate`, {
            headers: {
                'Authorization': `Bearer ${state.accessToken}`
            }
        });
        
        const data = await response.json();
        
        hideLoading();
        
        if (response.ok) {
            state.otp.text = data.otp_text;
            state.otp.expiresAt = Date.now() + (data.expires_in * 1000);
            
            document.getElementById('otpTextDisplay').textContent = data.otp_text;
            document.getElementById('otpStep1').style.display = 'none';
            document.getElementById('otpStep2').style.display = 'block';
            
            // Start countdown
            startOTPCountdown();
        } else {
            showToast(data.detail || 'Failed to generate OTP', 'error');
        }
    } catch (error) {
        hideLoading();
        console.error('OTP error:', error);
        showToast('Network error', 'error');
    }
}

function startOTPCountdown() {
    const timerElement = document.getElementById('otpTimer');
    
    if (state.otp.timerInterval) {
        clearInterval(state.otp.timerInterval);
    }
    
    state.otp.timerInterval = setInterval(() => {
        const remaining = Math.max(0, state.otp.expiresAt - Date.now());
        const seconds = Math.ceil(remaining / 1000);
        
        timerElement.textContent = `Expires in: ${seconds}s`;
        
        if (remaining <= 0) {
            clearInterval(state.otp.timerInterval);
            timerElement.textContent = 'OTP Expired';
            showToast('OTP expired. Please generate a new one.', 'error');
        }
    }, 1000);
}

async function verifyOTP() {
    if (!audioBlobs.otp) {
        showStatus('otpStatus', 'Please record the OTP', 'error');
        return;
    }
    
    showLoading('Verifying OTP...');
    
    try {
        const formData = new FormData();
        formData.append('audio', audioBlobs.otp, 'otp.webm');
        
        const response = await fetch(`${CONFIG.API_BASE_URL}/api/v1/banking/otp/verify`, {
            method: 'POST',
            headers: {
                'Authorization': `Bearer ${state.accessToken}`
            },
            body: formData
        });
        
        const data = await response.json();
        
        hideLoading();
        
        if (data.success) {
            showToast('OTP verified successfully!', 'success');
            closeModal('otpModal');
            resetOTPForm();
        } else {
            showStatus('otpStatus', data.error || 'OTP verification failed', 'error');
        }
    } catch (error) {
        hideLoading();
        console.error('OTP verify error:', error);
        showStatus('otpStatus', 'Network error', 'error');
    }
}

function resetOTPForm() {
    audioBlobs.otp = null;
    state.otp.text = null;
    if (state.otp.timerInterval) {
        clearInterval(state.otp.timerInterval);
    }
    document.getElementById('otpAudioPreview').style.display = 'none';
    document.getElementById('otpRecordBtn').querySelector('span').textContent = 'Record OTP';
}

// ===== Voice Command Processing =====
function setupVoiceCommand() {
    // Already set up in setupRecordingButtons
}

async function processVoiceCommand(audioBlob) {
    const transcriptionDisplay = document.getElementById('transcriptionDisplay');
    const commandResult = document.getElementById('commandResult');
    
    transcriptionDisplay.innerHTML = '<p class="placeholder">Processing...</p>';
    commandResult.innerHTML = '';
    
    showLoading('Processing your command...');
    
    try {
        const formData = new FormData();
        formData.append('audio', audioBlob, 'command.webm');
        
        const response = await fetch(`${CONFIG.API_BASE_URL}/api/v1/banking/voice-command`, {
            method: 'POST',
            headers: {
                'Authorization': `Bearer ${state.accessToken}`
            },
            body: formData
        });
        
        const data = await response.json();
        
        hideLoading();
        
        if (response.ok) {
            // Show transcription
            transcriptionDisplay.innerHTML = `<p class="transcribed-text">"${data.transcription}"</p>`;
            
            // Show result
            if (data.result) {
                if (data.result.balance !== undefined) {
                    state.user.balance = data.result.balance;
                    document.getElementById('balanceDisplay').textContent = formatCurrency(data.result.balance);
                }
                
                // Handle transfer requests that require OTP verification
                if (data.result.requires_otp && data.result.recipient_user_id) {
                    // Auto-fill transfer form and show modal
                    document.getElementById('recipientId').value = data.result.recipient_user_id;
                    document.getElementById('transferAmount').value = data.result.amount;
                    
                    commandResult.innerHTML = `
                        <div class="result-card warning">
                            <i class="fas fa-shield-alt"></i>
                            ${data.result.message}
                            <button class="btn btn-primary btn-sm" onclick="showTransferModal()" style="margin-top: 10px;">
                                <i class="fas fa-lock"></i> Verify Transfer with OTP
                            </button>
                        </div>
                    `;
                    return;
                }
                
                if (data.result.new_balance !== undefined) {
                    state.user.balance = data.result.new_balance;
                    document.getElementById('balanceDisplay').textContent = formatCurrency(data.result.new_balance);
                    await loadTransactions();
                }
                
                const message = data.result.message || (data.result.success ? 'Command executed successfully' : data.result.error);
                const isSuccess = data.result.success !== false;
                
                commandResult.innerHTML = `
                    <div class="result-card ${isSuccess ? '' : 'error'}">
                        <i class="fas fa-${isSuccess ? 'check-circle' : 'times-circle'}"></i>
                        ${message}
                    </div>
                `;
            } else {
                commandResult.innerHTML = `
                    <div class="result-card">
                        <p><strong>Intent:</strong> ${data.intent}</p>
                        <p><strong>Confidence:</strong> ${(data.confidence * 100).toFixed(1)}%</p>
                    </div>
                `;
            }
        } else {
            transcriptionDisplay.innerHTML = '<p class="placeholder">Failed to process command</p>';
            commandResult.innerHTML = `
                <div class="result-card error">
                    ${data.detail || 'Error processing command'}
                </div>
            `;
        }
    } catch (error) {
        hideLoading();
        console.error('Voice command error:', error);
        transcriptionDisplay.innerHTML = '<p class="placeholder">Network error</p>';
        commandResult.innerHTML = `
            <div class="result-card error">
                Failed to process command. Please check your connection.
            </div>
        `;
    }
}

// ===== Utility Functions =====
function formatCurrency(amount) {
    return new Intl.NumberFormat('en-US', {
        style: 'currency',
        currency: 'USD'
    }).format(amount);
}

function formatTime(ms) {
    const seconds = Math.floor(ms / 1000);
    const minutes = Math.floor(seconds / 60);
    const remainingSeconds = seconds % 60;
    return `${minutes.toString().padStart(2, '0')}:${remainingSeconds.toString().padStart(2, '0')}`;
}

function formatDate(dateString) {
    if (!dateString) return 'Unknown date';
    const date = new Date(dateString);
    return date.toLocaleDateString('en-US', {
        year: 'numeric',
        month: 'short',
        day: 'numeric',
        hour: '2-digit',
        minute: '2-digit'
    });
}

function showStatus(elementId, message, type) {
    const element = document.getElementById(elementId);
    if (element) {
        element.textContent = message;
        element.className = `form-status show ${type}`;
    }
}

function showToast(message, type = 'info') {
    const container = document.getElementById('toastContainer');
    const toast = document.createElement('div');
    toast.className = `toast ${type}`;
    
    const icon = type === 'success' ? 'check-circle' : type === 'error' ? 'times-circle' : 'info-circle';
    toast.innerHTML = `<i class="fas fa-${icon}"></i><span>${message}</span>`;
    
    container.appendChild(toast);
    
    setTimeout(() => {
        toast.style.animation = 'slideIn 0.3s ease reverse';
        setTimeout(() => toast.remove(), 300);
    }, 4000);
}

function showLoading(text = 'Processing...') {
    document.getElementById('loadingText').textContent = text;
    document.getElementById('loadingOverlay').classList.add('active');
}

function hideLoading() {
    document.getElementById('loadingOverlay').classList.remove('active');
}

// ===== Expose functions for inline handlers =====
window.showPage = showPage;
window.quickAction = quickAction;
window.showTransferModal = showTransferModal;
window.showOTPModal = showOTPModal;
window.closeModal = closeModal;
