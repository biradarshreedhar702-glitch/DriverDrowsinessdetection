(function () {
    const consoleEl = document.querySelector(".camera-console");

    if (!consoleEl) {
        return;
    }

    const detectUrl = consoleEl.dataset.detectUrl;
    const feed = document.getElementById("detectionFeed");
    const sourceVideo = document.getElementById("videoFeed");
    const canvas = document.getElementById("canvas");
    const canvasContext = canvas.getContext("2d");
    const placeholder = document.getElementById("cameraPlaceholder");
    const startButton = document.getElementById("startCameraButton");
    const stopButton = document.getElementById("stopCameraButton");
    const stateLabel = document.getElementById("cameraStateLabel");
    const statusText = document.getElementById("cameraStatusText");
    const permissionText = document.getElementById("cameraPermissionText");
    const cameraDot = document.getElementById("cameraDot");
    let cameraStream = null;
    let detectionTimer = null;
    let detectionRunning = false;
    let frameProcessing = false;

    function setState(state, message) {
        stateLabel.textContent = state;
        statusText.textContent = message;
        cameraDot.className = "live-dot";

        if (state === "Camera running") {
            cameraDot.classList.add("active");
            return;
        }

        if (state === "Camera error") {
            cameraDot.classList.add("error");
            return;
        }

        cameraDot.classList.add("idle");
    }

    function setPermission(message, tone) {
        permissionText.textContent = message;
        permissionText.className = "permission-note";

        if (tone) {
            permissionText.classList.add(tone);
        }
    }

    async function requestCameraPermission() {
        if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
            setPermission("Browser camera permission API is unavailable. Use a modern browser.", "error");
            return null;
        }

        try {
            setPermission("Waiting for camera permission...", "warning");
            const stream = await navigator.mediaDevices.getUserMedia({
                video: {
                    width: { ideal: 960 },
                    height: { ideal: 540 },
                    facingMode: "user",
                },
                audio: false,
            });
            setPermission("Camera permission granted. Detection is using the browser camera stream.", "success");
            return stream;
        } catch (error) {
            setPermission("Camera permission was blocked. Allow camera access in the browser and try again.", "error");
            setState("Camera error", "Camera permission is required before detection can start.");
            return null;
        }
    }

    function scheduleNextFrame() {
        if (!detectionRunning) {
            return;
        }

        detectionTimer = window.setTimeout(processFrame, 120);
    }

    function captureFrame() {
        const width = sourceVideo.videoWidth || 640;
        const height = sourceVideo.videoHeight || 360;
        canvas.width = width;
        canvas.height = height;
        canvasContext.drawImage(sourceVideo, 0, 0, width, height);
        return canvas.toDataURL("image/jpeg", 0.82);
    }

    async function processFrame() {
        if (!detectionRunning || frameProcessing || sourceVideo.readyState < 2) {
            scheduleNextFrame();
            return;
        }

        frameProcessing = true;

        try {
            const image = captureFrame();
            const response = await fetch(detectUrl, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ image }),
            });
            const result = await response.json();

            if (!response.ok) {
                throw new Error(result.error || "Detection failed.");
            }

            if (detectionRunning) {
                feed.src = result.image;
                feed.hidden = false;
                setState(
                    result.drowsy ? "Drowsiness detected" : "Camera running",
                    result.drowsy
                        ? "Warning active. Eyes appear closed for too long."
                        : "Laptop camera is enabled and drowsiness detection is active."
                );
            }
        } catch (error) {
            setState("Camera error", error.message || "Detection could not process the camera frame.");
        } finally {
            frameProcessing = false;
            scheduleNextFrame();
        }
    }

    async function startCamera() {
        startButton.disabled = true;
        stopButton.disabled = true;
        setState("Camera starting", "Requesting permission to use the laptop camera.");

        const permittedStream = await requestCameraPermission();

        if (!permittedStream) {
            feed.removeAttribute("src");
            feed.hidden = true;
            sourceVideo.hidden = true;
            placeholder.hidden = false;
            startButton.textContent = "Enable camera";
            startButton.disabled = false;
            stopButton.disabled = true;
            return;
        }

        cameraStream = permittedStream;
        sourceVideo.srcObject = cameraStream;
        sourceVideo.hidden = false;
        await sourceVideo.play();
        detectionRunning = true;
        feed.hidden = false;
        placeholder.hidden = true;
        startButton.textContent = "Camera enabled";
        startButton.disabled = true;
        stopButton.disabled = false;
        setState("Camera running", "Laptop camera is enabled and drowsiness detection is active.");
        processFrame();
    }

    function stopCamera() {
        detectionRunning = false;
        frameProcessing = false;
        window.clearTimeout(detectionTimer);

        if (cameraStream) {
            cameraStream.getTracks().forEach(function (track) {
                track.stop();
            });
        }

        cameraStream = null;
        sourceVideo.pause();
        sourceVideo.srcObject = null;
        feed.removeAttribute("src");
        feed.hidden = true;
        sourceVideo.hidden = true;
        placeholder.hidden = false;
        startButton.textContent = "Enable camera";
        startButton.disabled = false;
        stopButton.disabled = true;
        setPermission("Camera stream is stopped. Permission will be checked again when detection starts.", "warning");
        setState("Camera off", "Camera stopped. Click Enable camera to start again.");
    }

    startButton.addEventListener("click", startCamera);
    stopButton.addEventListener("click", stopCamera);

    stopCamera();
})();
