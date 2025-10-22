from flask import Flask, render_template, request, jsonify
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
    return render_template('chat.html')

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