#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import streamlit as st
import asyncio
from agents.curriculum_agent import CurriculumAgent
from agents.script_agent import ScriptAgent
from core.character_manager import CharacterManager
from core.video_generator import VideoGenerator
from core.tts_manager import TTSManager
from agents.qa_agent import QAAgent
import json

st.set_page_config(page_title="AI Content Factory", page_icon="🎬", layout="wide")

def main():
    st.title("🎬 AI-Driven Content Factory")
    st.markdown("Transform topics into structured educational video content")
    
    # Sidebar for configuration
    with st.sidebar:
        st.header("Configuration")
        num_lessons = st.slider("Number of Lessons", 1, 5, 3)
        video_length = st.selectbox("Video Length (seconds)", [10, 90, 120])
        language = st.selectbox("Language", ["English", "Spanish", "Hindi"])
        use_test_assets = st.checkbox("Use test assets (no API costs)")
    
    # Main content area
    tab1, tab2, tab3, tab4 = st.tabs(["📚 Curriculum", "🎭 Characters", "🎥 Generate", "📊 QA Report"])
    
    with tab1:
        st.header("Step 1: Generate Curriculum")
        topic = st.text_input("Enter your topic:", placeholder="e.g., Introduction to Machine Learning")
        
        if st.button("Generate Curriculum"):
            if topic:
                with st.spinner("Generating curriculum..."):
                    if use_test_assets:
                        # Try to load from dummy lessons
                        import os, json
                        from config import Config
                        if os.path.exists(Config.DUMMY_LESSONS_JSON):
                            with open(Config.DUMMY_LESSONS_JSON, 'r') as f:
                                curriculum = json.load(f)
                        else:
                            curriculum = asyncio.run(generate_curriculum(topic, num_lessons))
                            # Persist for reuse
                            os.makedirs(Config.DUMMY_DIR, exist_ok=True)
                            with open(Config.DUMMY_LESSONS_JSON, 'w') as f:
                                json.dump(curriculum, f, indent=2)
                    else:
                        curriculum = asyncio.run(generate_curriculum(topic, num_lessons))
                        # Persist last generated lessons for testing reuse
                        try:
                            import os, json
                            from config import Config
                            os.makedirs(Config.DUMMY_DIR, exist_ok=True)
                            with open(Config.DUMMY_LESSONS_JSON, 'w') as f:
                                json.dump(curriculum, f, indent=2)
                        except Exception:
                            pass
                    st.session_state['curriculum'] = curriculum
                    
                    for i, lesson in enumerate(curriculum['lessons'], 1):
                        with st.expander(f"Lesson {i}: {lesson['title']}"):
                            st.write(f"**Introduction:** {lesson['introduction']}")
                            st.write(f"**Main Content:** {lesson['main_body']}")
                            st.write(f"**Summary/CTA:** {lesson['summary']}")
    
    with tab2:
        st.header("Step 2: Character Management")
        
        col1, col2 = st.columns(2)
        with col1:
            st.subheader("Create New Character")
            char_name = st.text_input("Character Name")
            char_description = st.text_area("Visual Description")
            voice_style = st.selectbox("Voice Style", ["Professional", "Friendly", "Energetic", "Calm"])
            gender = st.selectbox("Gender", ["Male", "Female", "Neutral"])
            
            if st.button("Add Character"):
                if char_name and char_description:
                    character_manager = CharacterManager()
                    character_manager.add_character({
                        "name": char_name,
                        "description": char_description,
                        "voice_style": voice_style,
                        "gender": gender
                    })
                    st.success(f"Character '{char_name}' added successfully!")
                else:
                    st.warning("Please fill in character name and description.")
        
        with col2:
            st.subheader("Character Library")
            character_manager = CharacterManager()
            characters = character_manager.get_all_characters()
            if characters:
                for char in characters:
                    st.write(f"**{char['name']}** - {char['voice_style']} voice ({char['gender']})")
            else:
                st.info("No characters created yet. Add some characters to get started!")
    
    with tab3:
        st.header("Step 3: Generate Videos")
        
        col_a, col_b = st.columns(2)
        with col_a:
            start_normal = st.button("Generate Video Content")
        with col_b:
            start_test = st.button("Test with Dummy Assets")
        
        if start_normal or start_test:
            if 'curriculum' in st.session_state:
                progress_bar = st.progress(0)
                status_text = st.empty()
                
                curriculum = st.session_state['curriculum']
                videos = []
                current_use_test = use_test_assets or start_test
                
                try:
                    for i, lesson in enumerate(curriculum['lessons']):
                        status_text.text(f"Processing Lesson {i+1}...")
                        progress_bar.progress((i + 1) / len(curriculum['lessons']))
                        
                        # Generate script with characters
                        if current_use_test:
                            # Load or create per-lesson script
                            import os, json
                            from config import Config
                            script_path = Config.DUMMY_SCRIPT_PATTERN.format(index=i+1)
                            if os.path.exists(script_path):
                                with open(script_path, 'r') as f:
                                    script = json.load(f)
                            else:
                                script = asyncio.run(generate_script(lesson))
                                os.makedirs(Config.DUMMY_DIR, exist_ok=True)
                                with open(script_path, 'w') as f:
                                    json.dump(script, f, indent=2)
                            # Attach pre-saved asset paths if present
                            for s_idx, scene in enumerate(script.get('scenes', []), start=1):
                                scene['image_path'] = os.path.join('dummy_assets/images', f'scene_{s_idx}.png')
                                scene['audio_path'] = os.path.join('dummy_assets/speeches', f'scene_{s_idx}.mp3')
                        else:
                            script = asyncio.run(generate_script(lesson))
                            # Persist latest script for testing reuse
                            try:
                                import os, json
                                from config import Config
                                os.makedirs(Config.DUMMY_DIR, exist_ok=True)
                                script_path = Config.DUMMY_SCRIPT_PATTERN.format(index=i+1)
                                with open(script_path, 'w') as f:
                                    json.dump(script, f, indent=2)
                            except Exception:
                                pass
                        
                        # Guard: skip if script or scenes are empty
                        if not script or not script.get('scenes'):
                            st.error(f"No scenes returned for lesson {i+1}. Skipping video generation for this lesson.")
                            continue
                        
                        # Generate video
                        video_path = asyncio.run(generate_video(script, video_length))
                        videos.append(video_path)
                        
                    st.session_state['videos'] = videos
                    st.success("✅ All videos generated successfully!")
                    
                    # Display video previews
                    for i, video_path in enumerate(videos, 1):
                        st.subheader(f"Lesson {i} Video")
                        if video_path:
                            st.video(video_path)
                        else:
                            st.error(f"Failed to generate video for lesson {i}")
                            
                except Exception as e:
                    st.error(f"Error generating videos: {str(e)}")
                    
            else:
                st.warning("Please generate a curriculum first!")
    
    with tab4:
        st.header("Step 4: Quality Assurance")
        
        if st.button("Run QA Checks"):
            if 'videos' in st.session_state:
                qa_agent = QAAgent()
                qa_results = asyncio.run(qa_agent.run_checks(st.session_state['videos']))
                
                # Display QA results
                col1, col2, col3 = st.columns(3)
                
                with col1:
                    st.metric("Audio Sync", f"{qa_results['audio_sync']:.1f}%", 
                             "✅ Pass" if qa_results['audio_sync'] > 90 else "⚠️ Review")
                
                with col2:
                    st.metric("Character Consistency", f"{qa_results['character_consistency']:.1f}%", 
                             "✅ Pass" if qa_results['character_consistency'] > 90 else "⚠️ Review")
                
                with col3:
                    st.metric("Caption Alignment", f"{qa_results['caption_alignment']:.1f}%", 
                             "✅ Pass" if qa_results['caption_alignment'] > 90 else "⚠️ Review")
                
                # Detailed report
                with st.expander("Detailed QA Report"):
                    st.json(qa_results['details'])
                    
                # Show issues if any
                if qa_results.get('issues'):
                    st.subheader("Issues Found:")
                    for issue in qa_results['issues']:
                        st.warning(f"⚠️ {issue}")
                        
            else:
                st.warning("Please generate videos first!")

async def generate_curriculum(topic, num_lessons):
    try:
        agent = CurriculumAgent()
        return await agent.generate(topic, num_lessons)
    except Exception as e:
        st.error(f"Error generating curriculum: {str(e)}")
        return {"topic": topic, "lessons": []}

async def generate_script(lesson):
    try:
        agent = ScriptAgent()
        return await agent.generate(lesson)
    except Exception as e:
        st.error(f"Error generating script: {str(e)}")
        return {"scenes": []}

async def generate_video(script, length):
    try:
        generator = VideoGenerator()
        return await generator.create_video(script, length)
    except Exception as e:
        st.error(f"Error generating video: {str(e)}")
        return None

if __name__ == "__main__":
    main()