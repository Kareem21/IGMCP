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
                Perform a DEEP EDITING ANALYSIS of this video, focusing exclusively on editing techniques and style:

                ## 1. CUT TYPES AND TRANSITIONS
                - **Cuts Used**: Identify all types (jump cuts, match cuts, L-cuts, J-cuts, smash cuts, cross cuts)
                - **Cut Frequency**: Approximately how many cuts per minute? Is the video fast or slow-paced?
                - **Transitions**: Types used (straight cuts, dissolve/fade, wipe, dip to black, etc.)
                - **Cut Patterns**: Does the editor follow any rhythmic or musical pattern?

                ## 2. RHYTHM AND PACING (SPEED)
                - **Overall Speed**: Fast/dynamic editing vs slow/contemplative
                - **Rhythm Variation**: How the pace changes throughout the video
                - **Cut Timing**: Cuts on the beat of music? Audio synchronization?
                - **Average Take Duration**: Short takes (<2s) vs long takes (>5s)
                - **Acceleration/Deceleration**: Moments where pace intentionally changes

                ## 3. EDITING STYLE
                - **General Style**: Cinematic, documentary, music video, vlog, tutorial, corporate
                - **Influences**: Resembles YouTube/TikTok/Instagram editing? Specific creator's style?
                - **Continuity**: Invisible editing (smooth continuity) or visible jump cuts?
                - **Energy**: High energy (MTV style) vs calm (documentary)

                ## 4. B-ROLL AND SECONDARY FOOTAGE
                - **B-Roll Usage**: Frequency and purpose of B-roll
                - **B-Roll Types**: Coverage footage, visual illustrations, stock footage
                - **Integration**: How B-roll connects with main narrative
                - **Timing**: When and for how long B-roll appears

                ## 5. EDITING EFFECTS
                - **Speed Ramping**: Slow motion or time lapse?
                - **Dynamic Zoom**: Artificial zooms in editing (punch-ins)
                - **Reframing**: Post-production frame repositioning
                - **Glitches/VHS/Retro**: Stylistic distortion effects
                - **Split Screen**: Multiple simultaneous images

                ## 6. COLOR TREATMENT (COLOR GRADING)
                - **Color Palette**: Warm/cold colors, high/low saturation
                - **LUT or Preset**: Seems to use specific preset? (teal & orange, vintage, etc.)
                - **Consistency**: Consistent grading or varies by scene?
                - **Mood/Atmosphere**: How color affects the video's feeling

                ## 7. GRAPHIC ELEMENTS AND MOTION GRAPHICS
                - **Text Overlays**: Titles, captions, on-screen keywords
                - **Lower Thirds**: People identification or information
                - **Animations**: Motion graphics, animated icons, graphics
                - **Graphics Style**: Minimalist, bold, retro, modern

                ## 8. CAMERA WORK (Shooting Style)
                - **Shot Types**: Close-ups, medium shots, wide shots - proportion of each
                - **Camera Movement**: Handheld/shaky, gimbal/stabilized, tripod/static
                - **Camera Angles**: Eye-level, low angle, high angle, dutch angle
                - **Shooting Quality**: Professional quality, semi-pro, smartphone

                ## 9. AUDIO EDITING
                - **Sound Mixing**: Balance between voice, music, and effects
                - **Sound Design**: Sound effects (whooshes, hits, impacts)
                - **Music**: How music influences editing rhythm
                - **Voice Treatment**: Voice processing (compression, EQ, reverb)

                ## 10. ADVANCED TECHNIQUES
                - **Parallel Montage**: Intercutting between multiple narrative lines
                - **Mise-en-scène**: Scene composition and art direction
                - **Visual Storytelling**: How editing tells the story visually
                - **Retention Tricks**: Techniques to maintain attention (pattern interrupt, curiosity gaps)

                ## 11. COMPARATIVE ANALYSIS
                - **Style References**: This editing style resembles which creator, film, or platform?
                - **Trends**: Uses current editing trends? (TikTok cuts, YouTube pacing)
                - **Originality**: What is unique about this editing?

                ## 12. METRICS AND PATTERNS
                - **ASL (Average Shot Length)**: Average duration of each shot
                - **Cuts per Minute**: Cuts per minute (CPM)
                - **Screen Time Distribution**: Time distribution among different shot types
                - **Pattern Recognition**: Repeated editing patterns

                ## 13. PRACTICAL INSIGHTS FOR REPLICATION
                - **Likely Software**: What software was likely used (Premiere, Final Cut, DaVinci, CapCut)
                - **Skill Level**: Basic, intermediate, or advanced editing?
                - **Estimated Time**: How long would it take to edit something similar
                - **Replication Tips**: How an editor could replicate this style
                - **Presets/Plugins**: Possible presets or plugins used

                ## 14. TEMPORAL ANALYSIS WITH TIMESTAMPS
                Provide a timeline with timestamps (MM:SS) showing:
                - Significant changes in editing style
                - Particularly notable editing moments
                - Specific examples of techniques mentioned above

                **IMPORTANT**: Be EXTREMELY specific and detailed. Use concrete examples with timestamps.
                Think like a professional editor analyzing another editor's work to learn and replicate the style.
                Format your response clearly and in a structured manner.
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
                "resumo": r"\*\*Resumo Geral\*\*:?\s*(.*?)(?=\*\*|$)",
                "visual": r"\*\*Análise Visual\*\*:?\s*(.*?)(?=\*\*|$)",
                "audio": r"\*\*Análise de Áudio\*\*:?\s*(.*?)(?=\*\*|$)",
                "edicao": r"\*\*Análise de Edição\*\*:?\s*(.*?)(?=\*\*|$)",
                "temas": r"\*\*Temas e Mensagens\*\*:?\s*(.*?)(?=\*\*|$)",
                "timestamps": r"\*\*Timestamps Importantes\*\*:?\s*(.*?)(?=\*\*|$)",
                "insights": r"\*\*Insights e Análise\*\*:?\s*(.*?)(?=\*\*|$)"
            }

            for key, pattern in patterns.items():
                match = re.search(pattern, response_text, re.DOTALL | re.IGNORECASE)
                if match:
                    sections[key] = match.group(1).strip()

        elif analysis_type == "editing_analysis":
            # Extract editing-specific sections
            import re

            patterns = {
                "cortes_transicoes": r"## 1\. TIPOS DE CORTES E TRANSIÇÕES\s*(.*?)(?=##|$)",
                "ritmo_pacing": r"## 2\. RITMO E PACING.*?\s*(.*?)(?=##|$)",
                "estilo": r"## 3\. ESTILO DE EDIÇÃO\s*(.*?)(?=##|$)",
                "broll": r"## 4\. B-ROLL E FOOTAGE SECUNDÁRIO\s*(.*?)(?=##|$)",
                "efeitos": r"## 5\. EFEITOS DE EDIÇÃO\s*(.*?)(?=##|$)",
                "color_grading": r"## 6\. TRATAMENTO DE COR.*?\s*(.*?)(?=##|$)",
                "graficos": r"## 7\. ELEMENTOS GRÁFICOS.*?\s*(.*?)(?=##|$)",
                "camera": r"## 8\. TRABALHO DE CÂMERA.*?\s*(.*?)(?=##|$)",
                "audio": r"## 9\. EDIÇÃO DE ÁUDIO\s*(.*?)(?=##|$)",
                "tecnicas_avancadas": r"## 10\. TÉCNICAS AVANÇADAS\s*(.*?)(?=##|$)",
                "comparativa": r"## 11\. ANÁLISE COMPARATIVA\s*(.*?)(?=##|$)",
                "metricas": r"## 12\. MÉTRICAS E PADRÕES\s*(.*?)(?=##|$)",
                "replicacao": r"## 13\. INSIGHTS PRÁTICOS PARA REPLICAÇÃO\s*(.*?)(?=##|$)",
                "timeline": r"## 14\. ANÁLISE TEMPORAL COM TIMESTAMPS\s*(.*?)(?=##|$)"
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
