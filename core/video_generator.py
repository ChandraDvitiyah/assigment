import os
import tempfile
import subprocess
from typing import Dict, List
from moviepy import *
from PIL import Image, ImageDraw, ImageFont
import numpy as np
from openai import AsyncOpenAI
from core.tts_manager import TTSManager
from config import Config
import requests
import io

class VideoGenerator:
    def __init__(self):
        self.resolution = (1920, 1080)
        self.fps = 30
        self.tts_manager = TTSManager()
        self.client = AsyncOpenAI(api_key=Config.OPENAI_API_KEY)
        # Ensure dummy directories exist
        os.makedirs(Config.DUMMY_IMAGE_DIR, exist_ok=True)
        os.makedirs(Config.DUMMY_SPEECH_DIR, exist_ok=True)
    
    async def create_video(self, script: Dict, target_duration: int) -> str:
        scenes = script.get('scenes', [])
        if not scenes:
            return None
        output_path = f"output_video_{os.urandom(4).hex()}.mp4"
        
        # If scenes include pre-saved audio paths, use them; otherwise generate and save to dummy folder
        voiceover_paths: list[str | None] = []
        for i, scene in enumerate(scenes):
            if scene.get('audio_path') and os.path.exists(scene['audio_path']):
                voiceover_paths.append(scene['audio_path'])
            elif scene.get('dialogue'):
                target_audio_path = os.path.join(Config.DUMMY_SPEECH_DIR, f"scene_{i+1}.mp3")
                try:
                    await self.tts_manager.generate_voiceover(
                        scene['dialogue'],
                        {
                            'gender': scene.get('character_gender', 'Female'),
                            'voice_style': scene.get('voice_style', 'Professional')
                        },
                        target_audio_path
                    )
                    voiceover_paths.append(target_audio_path)
                except Exception as e:
                    print(f"TTS failed for scene {i+1}: {e}")
                    voiceover_paths.append(None)
            else:
                voiceover_paths.append(None)
        
        # Create video clips for each scene with AI-generated images
        clips = []
        for i, scene in enumerate(scenes):
            try:
                clip = await self._create_scene_clip(scene, voiceover_paths[i], scene_index=i)
                if clip is not None:
                    clips.append(clip)
            except Exception as e:
                print(f"Failed to create clip for scene {i+1}: {e}")
        
        if not clips:
            print("No clips produced from scenes. Skipping video write.")
            return None
        
        # Concatenate all clips
        final_video = concatenate_videoclips(clips)
        
        # Add overlays and captions
        final_video = self._add_captions(final_video, scenes)
        
        # Write the final video
        final_video.write_videofile(
            output_path,
            fps=self.fps,
            codec='libx264',
            audio_codec='aac'
        )
        
        return output_path
    
    async def _create_scene_clip(self, scene: Dict, audio_path: str = None, scene_index: int | None = None) -> VideoClip:
        duration = scene.get('duration', 5)
        
        # Build/derive visual description from dialogue if missing
        visual_description = scene.get('visual')
        if not visual_description:
            try:
                visual_description = await self._derive_visual_from_dialogue(scene.get('dialogue', ''), scene.get('character'))
            except Exception:
                visual_description = scene.get('visual', '') or scene.get('dialogue', '') or 'Educational illustration'
        
        # If a pre-saved image exists for this scene, load it; else generate and save
        pre_image_path = scene.get('image_path')
        if pre_image_path and os.path.exists(pre_image_path):
            img = Image.open(pre_image_path).convert('RGB')
            img = img.resize(self.resolution, Image.LANCZOS)
            img_array = np.array(img)
            try:
                base_clip = ImageClip(img_array).with_duration(duration)
            except AttributeError:
                base_clip = ImageClip(img_array, duration=duration)
        else:
            # Create visual clip with generated image, and save it to dummy folder for reuse
            base_clip = await self._generate_visual(visual_description, duration, save_path=os.path.join(Config.DUMMY_IMAGE_DIR, f"scene_{(scene_index or 0)+1}.png"))
        
        # Add audio if available
        if audio_path and os.path.exists(audio_path):
            audio_clip = AudioFileClip(audio_path)
            duration = audio_clip.duration
            
            # Set audio to the visual clip
            try:
                # Try newer MoviePy syntax first
                final_clip = base_clip.with_audio(audio_clip)
            except AttributeError:
                # Fallback to older MoviePy syntax
                final_clip = base_clip.set_audio(audio_clip)
            return final_clip
        else:
            # Visual only
            return base_clip
    
    async def _derive_visual_from_dialogue(self, dialogue: str, character_name: str | None = None) -> str:
        """
        Use the LLM to convert dialogue into a strong image-generation prompt
        that best depicts what is being said.
        """
        dialogue = (dialogue or '').strip()
        if not dialogue:
            return 'Educational, professional illustration of the lesson topic'
        
        sys = "You convert dialogue into concise, vivid, photography/illustration prompts for image generation. Include setting, subject, key objects, composition, lighting, mood, and style. Avoid on-image text."
        user = f"Create a single-sentence image prompt that best illustrates this dialogue{f' by {character_name}' if character_name else ''}:\n\n{dialogue}\n\nPrompt:"
        resp = await self.client.chat.completions.create(
            messages=[
                {"role": "system", "content": sys},
                {"role": "user", "content": user}
            ],
            model=Config.LLM_MODEL,
            temperature=0.4
        )
        return (resp.choices[0].message.content or '').strip()
    
    async def _generate_visual(self, description: str, duration: float, save_path: str | None = None) -> VideoClip:
        try:
            # Generate image using OpenAI DALL·E 3
            response = await self.client.images.generate(
                model=Config.IMAGE_MODEL,
                prompt=f"Educational illustration: {description}. Professional, clean, suitable for learning content. High quality, detailed.",
                size="1792x1024",
                response_format="b64_json",
                n=1,
            )
            
            # Decode the generated image
            import base64
            b64_data = response.data[0].b64_json
            img_bytes = base64.b64decode(b64_data)
            img = Image.open(io.BytesIO(img_bytes)).convert("RGB")
            
            # Resize to video resolution
            img = img.resize(self.resolution, Image.LANCZOS)
            # Persist for reuse in dummy assets
            if save_path:
                try:
                    img.save(save_path, format='PNG')
                except Exception as e:
                    print(f"Failed to save generated image: {e}")
            
        except Exception as e:
            # Fallback to simple text-based visual
            print(f"Image generation failed: {e}. Using fallback.")
            img = self._create_fallback_image(description)
        
        # Convert to numpy array and create video clip
        img_array = np.array(img)
        try:
            # Try newer MoviePy syntax first
            clip = ImageClip(img_array).with_duration(duration)
        except AttributeError:
            # Fallback to older MoviePy syntax
            clip = ImageClip(img_array, duration=duration)
        
        return clip
    
    def _create_fallback_image(self, description: str) -> Image.Image:
        # Create a simple colored background with text as fallback
        img = Image.new('RGB', self.resolution, color=(64, 64, 128))
        draw = ImageDraw.Draw(img)
        
        # Add scene description as text
        font_size = 40
        try:
            font = ImageFont.truetype("arial.ttf", font_size)
        except:
            font = ImageFont.load_default()
        
        # Wrap text
        wrapped_text = self._wrap_text(description, 50)
        y_position = self.resolution[1] // 3
        
        for line in wrapped_text.split('\n'):
            text_bbox = draw.textbbox((0, 0), line, font=font)
            text_width = text_bbox[2] - text_bbox[0]
            x_position = (self.resolution[0] - text_width) // 2
            draw.text((x_position, y_position), line, fill=(255, 255, 255), font=font)
            y_position += font_size + 10
        
        return img
    
    def _add_captions(self, video: VideoClip, scenes: List[Dict]) -> VideoClip:
        caption_clips = []
        current_time = 0
        
        for scene in scenes:
            if 'captions' in scene and scene['captions']:
                caption_text = scene['captions']
                duration = scene.get('duration', 5)
                
                # Create text clip for caption - simplified for compatibility
                try:
                    caption_clip = TextClip(
                        caption_text,
                        font_size=30,
                        color='white'
                    ).set_position(('center', 'bottom')).set_start(current_time).set_duration(duration)
                except Exception:
                    try:
                        # Alternative parameter name
                        caption_clip = TextClip(
                            caption_text,
                            size=30,
                            color='white'
                        ).set_position(('center', 'bottom')).set_start(current_time).set_duration(duration)
                    except Exception:
                        # Skip captions if they don't work
                        print(f"Skipping captions for scene due to TextClip compatibility issues")
                        continue
                
                caption_clips.append(caption_clip)
            
            current_time += scene.get('duration', 5)
        
        # Composite captions onto video
        if caption_clips:
            video = CompositeVideoClip([video] + caption_clips)
        
        return video
    
    def _wrap_text(self, text: str, max_chars: int) -> str:
        words = text.split()
        lines = []
        current_line = []
        current_length = 0
        
        for word in words:
            if current_length + len(word) + 1 <= max_chars:
                current_line.append(word)
                current_length += len(word) + 1
            else:
                lines.append(' '.join(current_line))
                current_line = [word]
                current_length = len(word)
        
        if current_line:
            lines.append(' '.join(current_line))
        
        return '\n'.join(lines)