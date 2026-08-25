import os
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal, TypedDict
from urllib.parse import parse_qs, urlparse

import yt_dlp
from dotenv import load_dotenv
from openai import OpenAI
from youtube_transcript_api import YouTubeTranscriptApi
from youtube_transcript_api._errors import YouTubeTranscriptApiException


MAX_AUDIO_FILE_BYTES = 25 * 1024 * 1024
VIDEO_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{11}$")


class YoutubeTextResult(TypedDict):
    """YouTube 영상에서 가져온 텍스트와 출처 정보."""

    video_id: str
    source_url: str
    language: str
    source_type: Literal["youtube_caption", "audio_transcription"]
    transcript: str


class YoutubeProcessingError(RuntimeError):
    """YouTube 영상의 텍스트를 만들지 못했을 때 발생하는 오류."""


def extract_video_id(youtube_url: str) -> str:
    """지원하는 YouTube URL에서 11자리 영상 ID를 추출한다."""

    parsed_url = urlparse(youtube_url.strip())
    host = (parsed_url.hostname or "").lower()

    if host in {"youtu.be", "www.youtu.be"}:
        video_id = parsed_url.path.strip("/").split("/")[0]
    elif host == "youtube.com" or host.endswith(".youtube.com"):
        if parsed_url.path == "/watch":
            video_id = parse_qs(parsed_url.query).get("v", [""])[0]
        elif parsed_url.path.startswith(("/shorts/", "/embed/")):
            path_parts = parsed_url.path.strip("/").split("/")
            video_id = path_parts[1] if len(path_parts) > 1 else ""
        else:
            video_id = ""
    else:
        video_id = ""

    if not VIDEO_ID_PATTERN.fullmatch(video_id):
        raise ValueError("지원하지 않는 YouTube URL이거나 영상 ID가 올바르지 않습니다.")

    return video_id


def fetch_youtube_caption(video_id: str) -> YoutubeTextResult:
    """한국어를 우선하고 영어를 차선으로 YouTube 자막을 가져온다."""

    fetched_transcript = YouTubeTranscriptApi().fetch(
        video_id,
        languages=["ko", "en"],
    )
    transcript = " ".join(
        snippet.text.strip()
        for snippet in fetched_transcript
        if snippet.text.strip()
    )

    if not transcript:
        raise YoutubeProcessingError("YouTube 자막이 비어 있습니다.")

    return {
        "video_id": video_id,
        "source_url": f"https://www.youtube.com/watch?v={video_id}",
        "language": fetched_transcript.language_code,
        "source_type": "youtube_caption",
        "transcript": transcript,
    }


def download_youtube_audio(youtube_url: str, output_directory: Path) -> Path:
    """YouTube 영상에서 음성인식에 사용할 오디오 파일을 내려받는다."""

    output_template = str(output_directory / "audio.%(ext)s")
    download_options = {
        "format": "m4a/bestaudio[ext=m4a]/bestaudio/best",
        "outtmpl": output_template,
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
    }

    with yt_dlp.YoutubeDL(download_options) as downloader:
        downloader.extract_info(youtube_url, download=True)

    audio_files = [
        path
        for path in output_directory.glob("audio.*")
        if path.is_file() and path.suffix != ".part"
    ]
    if not audio_files:
        raise YoutubeProcessingError("YouTube 영상에서 오디오를 추출하지 못했습니다.")

    return audio_files[0]


def transcribe_audio(audio_path: Path) -> str:
    """OpenAI 음성인식 API로 오디오 파일을 텍스트로 변환한다."""

    if audio_path.stat().st_size > MAX_AUDIO_FILE_BYTES:
        raise YoutubeProcessingError(
            "오디오 파일이 음성인식 API의 25MB 제한을 초과했습니다."
        )

    load_dotenv()
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise YoutubeProcessingError("OPENAI_API_KEY 환경변수가 설정되지 않았습니다.")

    client = OpenAI(api_key=api_key)
    with audio_path.open("rb") as audio_file:
        transcription = client.audio.transcriptions.create(
            model="gpt-transcribe",
            file=audio_file,
        )

    transcript = transcription.text.strip()
    if not transcript:
        raise YoutubeProcessingError("음성인식 결과가 비어 있습니다.")

    return transcript


def transcribe_youtube_audio(
    youtube_url: str,
    video_id: str,
) -> YoutubeTextResult:
    """YouTube 오디오를 임시로 내려받아 텍스트로 변환한다."""

    with TemporaryDirectory(prefix="lecture_audio_") as temporary_directory:
        audio_path = download_youtube_audio(
            youtube_url,
            Path(temporary_directory),
        )
        transcript = transcribe_audio(audio_path)

    return {
        "video_id": video_id,
        "source_url": f"https://www.youtube.com/watch?v={video_id}",
        "language": "unknown",
        "source_type": "audio_transcription",
        "transcript": transcript,
    }


def get_youtube_text(youtube_url: str) -> YoutubeTextResult:
    """YouTube 자막을 우선 사용하고 없으면 오디오를 음성인식한다."""

    video_id = extract_video_id(youtube_url)

    try:
        return fetch_youtube_caption(video_id)
    except (YouTubeTranscriptApiException, YoutubeProcessingError):
        try:
            return transcribe_youtube_audio(youtube_url, video_id)
        except Exception as error:
            raise YoutubeProcessingError(
                "YouTube 자막 수집과 오디오 음성인식에 모두 실패했습니다."
            ) from error