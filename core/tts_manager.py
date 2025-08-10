import os
import tempfile
from typing import Dict, List
import asyncio
from openai import AsyncOpenAI
from config import Config

class TTSManager:
    def __init__(self):
        self.client = AsyncOpenAI(api_key=Config.OPENAI_API_KEY)
        self.voice_mapping = {
            "Male_Professional": "onyx",
            "Female_Professional": "nova",
            "Male_Friendly": "echo",
            "Female_Friendly": "shimmer",
            "Male_Energetic": "fable",
            "Female_Energetic": "alloy",
            "Male_Calm": "onyx",
            "Female_Calm": "nova"
        }
    
    async def generate_voiceover(self, text: str, character: Dict, output_path: str) -> str:
        # Construct voice key
        voice_key = f"{character['gender']}_{character['voice_style']}"
        voice = self.voice_mapping.get(voice_key, "alloy")
        
        # Use OpenAI TTS for generation
        response = await self.client.audio.speech.create(
            model=Config.TTS_MODEL,
            voice=voice,
            input=text,
            response_format="mp3"
        )
        
        # Save the audio content to file
        with open(output_path, "wb") as f:
            f.write(response.content)
        
        return output_path
    
    async def generate_batch_voiceovers(self, scenes: List[Dict]) -> List[str]:
        voiceover_paths = []
        
        for i, scene in enumerate(scenes):
            if 'dialogue' in scene and scene['dialogue']:
                temp_path = f"temp_audio_{i}.mp3"
                
                # Get character info
                character = {
                    'gender': scene.get('character_gender', 'Female'),
                    'voice_style': scene.get('voice_style', 'Professional')
                }
                
                await self.generate_voiceover(
                    scene['dialogue'],
                    character,
                    temp_path
                )
                voiceover_paths.append(temp_path)
            else:
                voiceover_paths.append(None)
        
        return voiceover_paths
    
    def ensure_voice_consistency(self, character_name: str, scenes: List[Dict]) -> bool:
        character_voices = {}
        
        for scene in scenes:
            if scene.get('character') == character_name:
                voice_key = f"{scene.get('character_gender')}_{scene.get('voice_style')}"
                if character_name in character_voices:
                    if character_voices[character_name] != voice_key:
                        return False
                else:
                    character_voices[character_name] = voice_key
        
        return True
    
    def get_available_voices(self) -> Dict:
        return self.voice_mapping
    
    def get_openai_voices(self) -> List[str]:
        return Config.AVAILABLE_VOICES