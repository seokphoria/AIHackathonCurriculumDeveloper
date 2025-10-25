from flask import Flask, request, jsonify
import boto3
import json

app = Flask(__name__)

class BedrockChatbot:
    def __init__(self):
        self.client = boto3.client(service_name="bedrock-runtime", region_name="us-west-2")
        self.model_id = "anthropic.claude-3-haiku-20240307-v1:0"
    
    def send_message(self, prompt):
        body = {
            "anthropic_version": "bedrock-2023-05-31",
            "max_tokens": 1000,
            "messages": [{"role": "user", "content": prompt}]
        }
        
        response = self.client.invoke_model(
            modelId=self.model_id,
            body=json.dumps(body)
        )
        
        response_body = json.loads(response["body"].read())
        return response_body["content"][0]["text"].strip()

chatbot = BedrockChatbot()

@app.route('/')
def index():
    return '''
    <!DOCTYPE html>
    <html>
    <head>
        <title>Bedrock Chatbot</title>
        <style>
            body { font-family: Arial, sans-serif; max-width: 800px; margin: 0 auto; padding: 20px; }
            #chat-container { border: 1px solid #ccc; height: 400px; overflow-y: scroll; padding: 10px; margin-bottom: 10px; background: #f9f9f9; }
            #input-container { display: flex; gap: 10px; }
            #message-input { flex: 1; padding: 10px; border: 1px solid #ccc; }
            #send-btn { padding: 10px 20px; background: #007bff; color: white; border: none; cursor: pointer; }
            .message { margin: 10px 0; padding: 10px; border-radius: 5px; }
            .user { background: #e3f2fd; text-align: right; }
            .bot { background: #ffffff; border-left: 3px solid #007bff; }
        </style>
    </head>
    <body>
        <h1>🤖 Bedrock Chatbot</h1>
        <div id="chat-container"></div>
        <div id="input-container">
            <input type="text" id="message-input" placeholder="Type your message..." onkeypress="if(event.key==='Enter') sendMessage()">
            <button id="send-btn" onclick="sendMessage()">Send</button>
        </div>

        <script>
            function addMessage(message, isUser) {
                const chatContainer = document.getElementById('chat-container');
                const messageDiv = document.createElement('div');
                messageDiv.className = 'message ' + (isUser ? 'user' : 'bot');
                messageDiv.innerHTML = (isUser ? '<strong>You:</strong> ' : '<strong>Bot:</strong> ') + message;
                chatContainer.appendChild(messageDiv);
                chatContainer.scrollTop = chatContainer.scrollHeight;
            }

            function sendMessage() {
                const input = document.getElementById('message-input');
                const message = input.value.trim();
                if (!message) return;

                addMessage(message, true);
                input.value = '';
                
                // Show loading
                addMessage('Thinking...', false);

                fetch('/chat', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify({message: message})
                })
                .then(response => response.json())
                .then(data => {
                    // Remove loading message
                    const chatContainer = document.getElementById('chat-container');
                    chatContainer.removeChild(chatContainer.lastChild);
                    
                    if (data.error) {
                        addMessage('Error: ' + data.error, false);
                    } else {
                        addMessage(data.response, false);
                    }
                })
                .catch(error => {
                    const chatContainer = document.getElementById('chat-container');
                    chatContainer.removeChild(chatContainer.lastChild);
                    addMessage('Error: ' + error, false);
                });
            }
        </script>
    </body>
    </html>
    '''

@app.route('/chat', methods=['POST'])
def chat():
    user_message = request.json.get('message')
    try:
        bot_response = chatbot.send_message(user_message)
        return jsonify({'response': bot_response})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

if __name__ == '__main__':
    app.run(debug=True)