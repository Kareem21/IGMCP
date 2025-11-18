"""
Video analysis service using Google Gemini API.
"""
import os
import logging
from pathlib import Path
from typing import Optional, Dict, Any, Callable

from google import genai
from google.genai import types

from ..core.config import settings

logger = logging.getLogger(__name__)


class VideoAnalyzer:
    """Video analyzer using Google Gemini API."""
    
    def __init__(self):
        """Initialize the video analyzer."""
        self.client = genai.Client(api_key=settings.gemini_api_key)
        self.model = "gemini-2.5-flash"
    
    def analyze_video(
        self, 
        video_path: str,
        analysis_type: str = "comprehensive",
        progress_callback: Optional[Callable[[float], None]] = None
    ) -> Dict[str, Any]:
        """
        Analyze video using Gemini API.
        
        Args:
            video_path: Path to the video file
            analysis_type: Type of analysis to perform
            progress_callback: Optional callback for progress updates
            
        Returns:
            Dictionary containing analysis results
        """
        try:
            if progress_callback:
                progress_callback(0.1)
            
            # Check if file exists and is valid
            if not os.path.exists(video_path):
                raise FileNotFoundError(f"Video file not found: {video_path}")

            # Validate file is not empty
            file_size = os.path.getsize(video_path)
            if file_size == 0:
                raise ValueError(f"Video file is empty: {video_path}")

            # Validate file extension
            if not video_path.lower().endswith(('.mp4', '.mov', '.avi', '.mkv', '.webm')):
                raise ValueError(f"Unsupported video format: {video_path}")

            logger.info(f"Video file validated: {video_path} ({file_size} bytes)")
            
            if progress_callback:
                progress_callback(0.2)
            
            # Upload video file to Gemini
            logger.info(f"Uploading video file: {video_path}")
            try:
                uploaded_file = self.client.files.upload(file=video_path)
                logger.info(f"Successfully uploaded file to Gemini. File ID: {uploaded_file.name}")
            except Exception as e:
                raise RuntimeError(f"Failed to upload video to Gemini: {str(e)}")

            # Wait for file to be processed
            logger.info("Waiting for file to be processed by Gemini...")
            import time
            max_wait = 120  # Maximum wait time in seconds
            wait_time = 0

            while wait_time < max_wait:
                try:
                    file_info = self.client.files.get(name=uploaded_file.name)
                    logger.info(f"File state: {file_info.state}")

                    if file_info.state == "ACTIVE":
                        logger.info("File is ready for processing!")
                        break
                    elif file_info.state == "FAILED":
                        raise RuntimeError("File processing failed!")

                    time.sleep(3)
                    wait_time += 3
                    logger.info(f"Waiting for file processing... ({wait_time}s/{max_wait}s)")
                except Exception as e:
                    logger.error(f"Error checking file status: {e}")
                    break

            if wait_time >= max_wait:
                logger.warning("Timeout waiting for file to be processed, proceeding anyway...")

            if progress_callback:
                progress_callback(0.5)

            # Generate analysis prompt based on type
            prompt = self._get_analysis_prompt(analysis_type)

            # Analyze the video
            logger.info("Starting video analysis with Gemini")
            try:
                response = self.client.models.generate_content(
                    model=self.model,
                    contents=[uploaded_file, prompt]
                )
                logger.info("Successfully received response from Gemini")
            except Exception as e:
                raise RuntimeError(f"Failed to analyze video with Gemini: {str(e)}")
            
            if progress_callback:
                progress_callback(0.9)
            
            # Parse and structure the response
            analysis_result = {
                "analysis_type": analysis_type,
                "model_used": self.model,
                "file_size": file_size,
                "raw_response": response.text,
                "structured_analysis": self._parse_analysis_response(response.text, analysis_type)
            }
            
            if progress_callback:
                progress_callback(1.0)
            
            logger.info("Video analysis completed successfully")
            return analysis_result
            
        except Exception as e:
            error_msg = f"Error analyzing video: {str(e)}"
            logger.error(error_msg)
            raise Exception(error_msg)
    
    def _get_analysis_prompt(self, analysis_type: str) -> str:
        """
        Get analysis prompt based on type.
        
        Args:
            analysis_type: Type of analysis to perform
            
        Returns:
            Formatted prompt string
        """
        prompts = {
            "comprehensive": """
                Provide a comprehensive analysis of this video:

                1. **General Summary**: Describe the main content of the video in 2-3 sentences

                2. **Visual Analysis**:
                   - Description of main scenes
                   - Important objects, people, or visual elements
                   - Visual quality and style

                3. **Audio Analysis**:
                   - Transcription of speech or narration (if any)
                   - Background music or sound effects
                   - Tone and emotion of audio

                4. **Editing Analysis**:
                   - Types of cuts used (jump cuts, match cuts, fast/slow cuts)
                   - Editing rhythm and speed (cuts per second, overall pacing)
                   - Transitions between scenes (straight cuts, fades, wipes, etc.)
                   - Use of B-roll and secondary footage
                   - Editing style (dynamic, cinematic, documentary, etc.)

                5. **Themes and Messages**:
                   - Main themes covered
                   - Video message or purpose
                   - Apparent target audience

                6. **Important Timestamps**:
                   - Key moments with timestamps (MM:SS format)
                   - Significant scene or topic changes

                7. **Insights and Analysis**:
                   - Cultural or social context
                   - Notable production techniques
                   - Emotional or persuasive impact

                Format your response clearly and in a structured manner.
            """,
            
            "summary": """
                Provide a concise summary of this video including:
                1. Description of main content (2-3 sentences)
                2. Main points or messages
                3. Approximate duration and visual quality
                4. Suggested target audience

                Respond clearly and objectively.
            """,

            "transcription": """
                Transcribe all audio from this video, including:
                1. Complete speech and narration
                2. Timestamps for each segment (MM:SS format)
                3. Description of background music or sound effects
                4. Indication of pauses or tone changes

                Format as a professional transcription.
            """,

            "visual_description": """
                Describe in detail the visual elements of this video:
                1. Description of each main scene
                2. People, objects, and settings
                3. Colors, lighting, and visual style
                4. Camera movements and transitions
                5. Visible text or graphics

                Be specific and detailed in the visual description.
            """,

            "editing_analysis": """
                Analyze this video's editing style and provide a STEP-BY-STEP GUIDE to replicate it.

                ## 1. EDITING STYLE OVERVIEW (2-3 sentences)
                - Overall style: Fast/slow pacing, energy level, platform influence (YouTube/TikTok/Instagram)
                - Cut frequency: Approximate cuts per minute
                - Main editing techniques used (jump cuts, L-cuts, J-cuts, match cuts, etc.)

                ## 2. HOW TO REPLICATE THIS EDITING

                ### Step 1: PRE-PRODUCTION SETUP
                - **Software needed**: Which editing software (Premiere, Final Cut, DaVinci, CapCut)
                - **Assets to prepare**: What footage types you'll need (A-roll, B-roll, etc.)
                - **Skill level required**: Beginner/Intermediate/Advanced

                ### Step 2: CUTTING & PACING
                - **Cut timing**: Exactly how often to cut (e.g., "cut every 2-3 seconds" or "cut on music beats")
                - **Cut types to use**: Which specific cuts to apply when (jump cuts for energy, L-cuts for flow, etc.)
                - **Pacing pattern**: How to vary rhythm throughout (e.g., "fast cuts for first 10s, then slow down")
                - **Timestamps examples**: Point to specific moments (MM:SS) showing key cutting techniques

                ### Step 3: VISUAL EFFECTS & MOTION
                - **Zooms/Punch-ins**: When and how much to zoom (e.g., "1.2x punch-in on key words")
                - **Speed effects**: Where to use slow-mo or speed ramps
                - **Transitions**: Which transitions to use between scenes (straight cut, fade, dissolve)
                - **B-roll integration**: When to cut away to B-roll and for how long

                ### Step 4: COLOR GRADING
                - **Color treatment**: Specific LUT/preset to use (e.g., "teal & orange", "high contrast vintage")
                - **Settings**: Approximate saturation, contrast, warmth levels
                - **Tools**: Free presets or plugins that achieve this look

                ### Step 5: GRAPHICS & TEXT
                - **Text style**: Font type, size, animation style (kinetic text, static, fade-in)
                - **Placement**: Where text appears on screen
                - **Timing**: How long text stays visible

                ### Step 6: AUDIO EDITING
                - **Music selection**: Type of background music (energetic, calm, lo-fi, etc.)
                - **Sound effects**: Which SFX to add (whooshes on cuts, hits on text, etc.)
                - **Mixing levels**: Rough volume levels (music vs voice)

                ## 3. KEY TIMESTAMPS TO STUDY
                List 3-5 specific timestamps (MM:SS) showing the best examples of:
                - The cutting style
                - Visual effects usage
                - B-roll integration
                - Any unique techniques

                ## 4. QUICK REPLICATION CHECKLIST
                Provide a numbered checklist (5-7 items) someone can follow to achieve this style, e.g.:
                1. Cut every 2-3 seconds for high energy
                2. Apply teal & orange LUT in color grading
                3. Add 1.2x punch-in zoom on keywords
                4. Insert whoosh sound effect on every cut
                5. Use kinetic text for emphasis (2-3 times per video)

                **IMPORTANT**:
                - Focus on ACTIONABLE steps, not just descriptions
                - Include specific numbers (cut frequency, zoom amount, timing)
                - Mention free tools/presets where possible
                - Use timestamps to show examples
                - Think: "If I follow these exact steps, can I replicate this?"
            """
        }
        
        return prompts.get(analysis_type, prompts["comprehensive"])
    
    def _parse_analysis_response(self, response_text: str, analysis_type: str) -> Dict[str, Any]:
        """
        Parse and structure the analysis response.

        Args:
            response_text: Raw response from Gemini
            analysis_type: Type of analysis performed

        Returns:
            Structured analysis data
        """
        # Basic parsing - can be enhanced with more sophisticated NLP
        sections = {}

        if analysis_type == "comprehensive":
            # Try to extract sections based on headers
            import re

            patterns = {
                "summary": r"\*\*General Summary\*\*:?\s*(.*?)(?=\*\*|$)",
                "visual": r"\*\*Visual Analysis\*\*:?\s*(.*?)(?=\*\*|$)",
                "audio": r"\*\*Audio Analysis\*\*:?\s*(.*?)(?=\*\*|$)",
                "editing": r"\*\*Editing Analysis\*\*:?\s*(.*?)(?=\*\*|$)",
                "themes": r"\*\*Themes and Messages\*\*:?\s*(.*?)(?=\*\*|$)",
                "timestamps": r"\*\*Important Timestamps\*\*:?\s*(.*?)(?=\*\*|$)",
                "insights": r"\*\*Insights and Analysis\*\*:?\s*(.*?)(?=\*\*|$)"
            }

            for key, pattern in patterns.items():
                match = re.search(pattern, response_text, re.DOTALL | re.IGNORECASE)
                if match:
                    sections[key] = match.group(1).strip()

        elif analysis_type == "editing_analysis":
            # Extract editing-specific sections
            import re

            patterns = {
                "style_overview": r"## 1\. EDITING STYLE OVERVIEW.*?\s*(.*?)(?=##|$)",
                "how_to_replicate": r"## 2\. HOW TO REPLICATE THIS EDITING\s*(.*?)(?=## 3\.|$)",
                "key_timestamps": r"## 3\. KEY TIMESTAMPS TO STUDY\s*(.*?)(?=## 4\.|$)",
                "replication_checklist": r"## 4\. QUICK REPLICATION CHECKLIST\s*(.*?)(?=##|$)"
            }

            for key, pattern in patterns.items():
                match = re.search(pattern, response_text, re.DOTALL | re.IGNORECASE)
                if match:
                    sections[key] = match.group(1).strip()

        return {
            "sections": sections,
            "full_text": response_text,
            "word_count": len(response_text.split()),
            "analysis_type": analysis_type
        }
