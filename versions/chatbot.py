import boto3
import json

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
    
    def chat(self):
        print("🤖 Bedrock Chatbot - Type 'quit' to exit")
        print("-" * 40)
        
        while True:
            user_input = input("\nYou: ").strip()
            
            if user_input.lower() in ['quit', 'exit', 'bye']:
                print("👋 Goodbye!")
                break
            
            if not user_input:
                continue
                
            try:
                print("🤖 Bot:", self.send_message(user_input))
            except Exception as e:
                print(f"❌ Error: {e}")

if __name__ == "__main__":
    chatbot = BedrockChatbot()
    chatbot.chat()