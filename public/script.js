document.addEventListener('DOMContentLoaded', () => {
    // Tab Switching Logic
    const tabBtns = document.querySelectorAll('.tab-btn');
    const tabContents = document.querySelectorAll('.tab-content');

    tabBtns.forEach(btn => {
        btn.addEventListener('click', () => {
            const tabId = btn.getAttribute('data-tab');

            tabBtns.forEach(b => b.classList.remove('active'));
            tabContents.forEach(c => c.classList.remove('active'));

            btn.classList.add('active');
            document.getElementById(`${tabId}-tab`).classList.add('active');
        });
    });

    // Chat Logic
    const chatMessages = document.getElementById('chat-messages');
    const userInput = document.getElementById('user-input');
    const sendBtn = document.getElementById('send-btn');
    const welcome = document.querySelector('.welcome-message');
    const quickBtns = document.querySelectorAll('.quick-btn');

    const addMessage = (text, isUser, latency = null) => {
        if (welcome) welcome.style.display = 'none';

        const msgDiv = document.createElement('div');
        msgDiv.className = `message ${isUser ? 'user-msg' : 'bot-msg'}`;

        let content = text;
        if (!isUser && latency) {
            content += `<span class="latency">Processed in ${latency.toFixed(2)}s</span>`;
        }

        msgDiv.innerHTML = content;
        chatMessages.appendChild(msgDiv);
        chatMessages.scrollTop = chatMessages.scrollHeight;
    };

    const showTyping = (container) => {
        const typingDiv = document.createElement('div');
        typingDiv.className = 'message bot-msg typing-container';
        typingDiv.innerHTML = `
            <div class="typing">
                <span></span><span></span><span></span>
            </div>
        `;
        container.appendChild(typingDiv);
        container.scrollTop = container.scrollHeight;
        return typingDiv;
    };

    const handleSend = async () => {
        const message = userInput.value.trim();
        if (!message) return;

        addMessage(message, true);
        userInput.value = '';

        const typingBox = showTyping(chatMessages);

        try {
            const response = await fetch('/query', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ message })
            });

            const data = await response.json();
            typingBox.remove();

            if (data.error) {
                addMessage(`❌ Error: ${data.error}`, false);
            } else {
                addMessage(data.response, false, data.latency);
            }
        } catch (error) {
            typingBox.remove();
            addMessage("❌ Connection failed. Ensure the backend is running.", false);
        }
    };

    sendBtn.addEventListener('click', handleSend);
    userInput.addEventListener('keypress', (e) => {
        if (e.key === 'Enter') handleSend();
    });

    quickBtns.forEach(btn => {
        btn.addEventListener('click', () => {
            userInput.value = btn.innerText.replace(/"/g, '');
            handleSend();
        });
    });

    // --- Productivity Logic ---
    let currentThreadId = null;
    let selectedTool = 'gmail';

    const toolCards = document.querySelectorAll('.tool-card');
    const taskContext = document.getElementById('task-context');
    const generateBtn = document.getElementById('generate-btn');
    const hitlInterface = document.getElementById('hitl-interface');
    const draftOutput = document.getElementById('draft-output');
    const verificationBadge = document.getElementById('verification-badge');
    const humanFeedback = document.getElementById('human-feedback');
    const updateBtn = document.getElementById('update-btn');
    const approveBtn = document.getElementById('approve-btn');
    const finalResult = document.getElementById('final-result');
    const deliveryMsg = document.getElementById('delivery-msg');
    const newTaskBtn = document.getElementById('new-task-btn');

    toolCards.forEach(card => {
        card.addEventListener('click', () => {
            toolCards.forEach(c => c.classList.remove('active'));
            card.classList.add('active');
            selectedTool = card.getAttribute('data-tool');
        });
    });

    const runProductivityAction = async (action, data = {}) => {
        const response = await fetch('/productivity/action', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                action,
                thread_id: currentThreadId,
                ...data
            })
        });
        return await response.json();
    };

    generateBtn.addEventListener('click', async () => {
        const context = taskContext.value.trim();
        if (!context) return alert('Please enter context');

        generateBtn.disabled = true;
        generateBtn.innerText = 'Generating...';

        try {
            const initResp = await fetch('/productivity/init', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    tool: selectedTool,
                    context: { detail: context }
                })
            });
            const initData = await initResp.json();
            currentThreadId = initData.thread_id;

            updateUI(initData.state);
        } catch (e) {
            alert('Failed to start productivity flow');
        } finally {
            generateBtn.disabled = false;
            generateBtn.innerText = 'Generate Initial Draft';
        }
    });

    const updateUI = (state) => {
        document.querySelector('.input-form').classList.add('hidden');
        hitlInterface.classList.remove('hidden');

        draftOutput.innerText = state.draft_content;

        const issues = state.verification_results.issues;
        if (issues.length === 0) {
            verificationBadge.innerText = 'Verified';
            verificationBadge.className = 'badge passed';
        } else {
            verificationBadge.innerText = `${issues.length} Warnings Found`;
            verificationBadge.className = 'badge failed';

            // Highlight issues
            const warnings = issues.map(i => `⚠️ ${i}`).join('\n');
            draftOutput.innerText += `\n\n--- AUTO-VERIFICATION WARNINGS ---\n${warnings}`;
        }
    };

    updateBtn.addEventListener('click', async () => {
        const feedback = humanFeedback.value.trim();
        if (!feedback) return;

        updateBtn.disabled = true;
        const resp = await runProductivityAction('feedback', { feedback });
        updateUI(resp.state);
        humanFeedback.value = '';
        updateBtn.disabled = false;
    });

    approveBtn.addEventListener('click', async () => {
        approveBtn.disabled = true;
        const resp = await runProductivityAction('approve');

        hitlInterface.classList.add('hidden');
        finalResult.classList.remove('hidden');
        deliveryMsg.innerText = resp.delivery_msg;
    });

    newTaskBtn.addEventListener('click', () => {
        finalResult.classList.add('hidden');
        document.querySelector('.input-form').classList.remove('hidden');
        taskContext.value = '';
    });

    userInput.focus();
});
