# AGENTS.md - System Agents Definition

This document defines the specialized "Agents" (autonomous modules) within the Smart Trading Alarm System. Each agent has a specific responsibility and interacts with others to fulfill the system's goals.

## 1. User Interface Agent (UI Agent)
-   **Role**: The frontend interaction manager.
-   **Responsibilities**:
    -   Render the main application window based on the provided design.
    -   Handle user inputs:
        -   Area selection requests.
        -   Price threshold configuration (parsing comma-separated strings).
        -   Start/Stop commands.
    -   Display real-time feedback:
        -   Monitoring status (Waiting, Running, Alerting).
        -   Current recognized price.
    -   Coordinate with the Selection Agent for screen area definition.
-   **Interaction**: Receives status updates from the Monitor Agent; sends configuration to the Monitor Agent.

## 2. Selection Agent
-   **Role**: The screen area definer.
-   **Responsibilities**:
    -   Create a transparent, full-screen overlay when requested.
    -   Capture mouse events (press, drag, release) to draw a selection rectangle.
    -   Calculate and return the absolute screen coordinates `(x, y, width, height)` of the selected region.
    -   Close the overlay upon selection completion.
-   **Interaction**: Triggered by the UI Agent; returns coordinates to the UI Agent.

## 3. Monitor Agent (Orchestrator)
-   **Role**: The central processing unit and workflow manager.
-   **Responsibilities**:
    -   Run the main monitoring loop (typically in a background thread).
    -   Invoke the Screen Capture Agent to get image data.
    -   Invoke the OCR Agent to parse the image.
    -   Compare the parsed price against the configured thresholds.
    -   Determine if an alert condition is met.
    -   Handle errors (e.g., OCR failure, invalid data).
-   **Interaction**: Orchestrates Capture, OCR, and Notification Agents; updates the UI Agent.

## 4. Screen Capture Agent
-   **Role**: The visual data acquirer.
-   **Responsibilities**:
    -   Interface with the operating system's display server (using `mss`).
    -   Capture a specific pixel region based on coordinates provided by the Monitor Agent.
    -   Return the raw image data efficiently.
-   **Interaction**: Called by the Monitor Agent.

## 5. OCR Agent (Optical Character Recognition)
-   **Role**: The data interpreter.
-   **Responsibilities**:
    -   Pre-process the raw image (grayscale, thresholding, resizing) to improve digit recognition.
    -   Execute the Tesseract engine (or alternative) to extract text.
    -   Clean and parse the text into a float value (handling currency symbols, commas, etc.).
    -   Return the valid numeric price or an error indicator.
-   **Interaction**: Called by the Monitor Agent.

## 6. Notification Agent
-   **Role**: The alerter.
-   **Responsibilities**:
    -   Play audio alarms (continuous or single beep depending on configuration).
    -   Manage the "Alarm Active" state.
    -   Stop the alarm when requested by the user.
-   **Interaction**: Triggered by the Monitor Agent; Controlled by the UI Agent.
