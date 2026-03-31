import os
import io
import json
import hashlib
import time
from typing import List, Optional, Dict, Any, Callable
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
import threading


class UploadStatus(str, Enum):
    PENDING = "pending"
    UPLOADING = "uploading"
    PAUSED = "paused"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass
class ChunkInfo:
    chunk_index: int
    chunk_size: int
    checksum: str
    status: UploadStatus = UploadStatus.PENDING
    upload_time: Optional[float] = None
    error_message: Optional[str] = None


@dataclass
class UploadProgress:
    file_id: str
    file_name: str
    total_size: int
    uploaded_size: int
    total_chunks: int
    uploaded_chunks: int
    progress_percentage: float
    status: UploadStatus
    speed_bytes_per_second: float
    estimated_remaining_seconds: float
    current_chunk: Optional[int] = None


@dataclass
class UploadSession:
    file_id: str
    file_name: str
    file_path: str
    total_size: int
    chunk_size: int
    total_chunks: int
    chunks: Dict[int, ChunkInfo] = field(default_factory=dict)
    status: UploadStatus = UploadStatus.PENDING
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            'file_id': self.file_id,
            'file_name': self.file_name,
            'file_path': self.file_path,
            'total_size': self.total_size,
            'chunk_size': self.chunk_size,
            'total_chunks': self.total_chunks,
            'chunks': {
                idx: {
                    'chunk_index': c.chunk_index,
                    'chunk_size': c.chunk_size,
                    'checksum': c.checksum,
                    'status': c.status.value,
                    'upload_time': c.upload_time,
                    'error_message': c.error_message
                }
                for idx, c in self.chunks.items()
            },
            'status': self.status.value,
            'created_at': self.created_at,
            'updated_at': self.updated_at,
            'metadata': self.metadata
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'UploadSession':
        session = cls(
            file_id=data['file_id'],
            file_name=data['file_name'],
            file_path=data.get('file_path', ''),
            total_size=data['total_size'],
            chunk_size=data['chunk_size'],
            total_chunks=data['total_chunks'],
            status=UploadStatus(data['status']),
            created_at=data.get('created_at', time.time()),
            updated_at=data.get('updated_at', time.time()),
            metadata=data.get('metadata', {})
        )

        for idx, chunk_data in data.get('chunks', {}).items():
            session.chunks[int(idx)] = ChunkInfo(
                chunk_index=chunk_data['chunk_index'],
                chunk_size=chunk_data['chunk_size'],
                checksum=chunk_data['checksum'],
                status=UploadStatus(chunk_data['status']),
                upload_time=chunk_data.get('upload_time'),
                error_message=chunk_data.get('error_message')
            )

        return session


class ChunkedUploader:
    DEFAULT_CHUNK_SIZE = 5 * 1024 * 1024
    MAX_FILE_SIZE = 1024 * 1024 * 1024
    SESSION_EXPIRY_SECONDS = 7 * 24 * 60 * 60

    def __init__(
        self,
        upload_dir: str,
        chunk_size: int = None,
        max_file_size: int = None,
        session_dir: str = None
    ):
        self.upload_dir = Path(upload_dir)
        self.temp_dir = self.upload_dir / ".temp"
        self.sessions_dir = Path(session_dir) if session_dir else self.upload_dir / ".sessions"
        self.chunk_size = chunk_size or self.DEFAULT_CHUNK_SIZE
        self.max_file_size = max_file_size or self.MAX_FILE_SIZE

        self.upload_dir.mkdir(parents=True, exist_ok=True)
        self.temp_dir.mkdir(parents=True, exist_ok=True)
        self.sessions_dir.mkdir(parents=True, exist_ok=True)

        self._sessions: Dict[str, UploadSession] = {}
        self._active_uploads: Dict[str, threading.Event] = {}
        self._upload_locks: Dict[str, threading.Lock] = {}

        self._load_sessions()

    def _generate_file_id(self, file_name: str, file_size: int) -> str:
        data = f"{file_name}_{file_size}_{time.time()}".encode()
        return hashlib.sha256(data).hexdigest()[:32]

    def _calculate_chunk_checksum(self, chunk_data: bytes) -> str:
        return hashlib.sha256(chunk_data).hexdigest()

    def create_upload_session(
        self,
        file_name: str,
        file_size: int,
        metadata: Dict[str, Any] = None
    ) -> UploadSession:
        if file_size > self.max_file_size:
            raise ValueError(f"File size exceeds maximum allowed size of {self.max_file_size} bytes")

        file_id = self._generate_file_id(file_name, file_size)
        total_chunks = (file_size + self.chunk_size - 1) // self.chunk_size

        session = UploadSession(
            file_id=file_id,
            file_name=file_name,
            file_path=str(self.upload_dir / file_name),
            total_size=file_size,
            chunk_size=self.chunk_size,
            total_chunks=total_chunks,
            metadata=metadata or {}
        )

        self._sessions[file_id] = session
        self._upload_locks[file_id] = threading.Lock()
        self._save_session(session)

        return session

    def resume_upload_session(self, file_id: str) -> Optional[UploadSession]:
        if file_id in self._sessions:
            return self._sessions[file_id]

        session_file = self.sessions_dir / f"{file_id}.json"
        if session_file.exists():
            try:
                with open(session_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                session = UploadSession.from_dict(data)

                if time.time() - session.updated_at < self.SESSION_EXPIRY_SECONDS:
                    self._sessions[file_id] = session
                    self._upload_locks[file_id] = threading.Lock()
                    return session
                else:
                    self._cleanup_session(file_id)
            except Exception:
                pass

        return None

    def upload_chunk(
        self,
        file_id: str,
        chunk_index: int,
        chunk_data: bytes,
        checksum: str = None
    ) -> ChunkInfo:
        if file_id not in self._sessions:
            session = self.resume_upload_session(file_id)
            if not session:
                raise ValueError(f"No upload session found for file_id: {file_id}")

        session = self._sessions[file_id]
        lock = self._upload_locks[file_id]

        with lock:
            if chunk_index < 0 or chunk_index >= session.total_chunks:
                raise ValueError(f"Invalid chunk index: {chunk_index}")

            if checksum is None:
                checksum = self._calculate_chunk_checksum(chunk_data)

            chunk_file = self.temp_dir / f"{file_id}.{chunk_index}"
            with open(chunk_file, 'wb') as f:
                f.write(chunk_data)

            chunk_info = ChunkInfo(
                chunk_index=chunk_index,
                chunk_size=len(chunk_data),
                checksum=checksum,
                status=UploadStatus.UPLOADING,
                upload_time=time.time()
            )

            session.chunks[chunk_index] = chunk_info
            session.updated_at = time.time()
            self._save_session(session)

        return chunk_info

    def verify_chunk(self, file_id: str, chunk_index: int, expected_checksum: str) -> bool:
        if file_id not in self._sessions:
            return False

        session = self._sessions[file_id]
        chunk_file = self.temp_dir / f"{file_id}.{chunk_index}"

        if not chunk_file.exists():
            return False

        with open(chunk_file, 'rb') as f:
            actual_checksum = self._calculate_chunk_checksum(f.read())

        return actual_checksum == expected_checksum

    def get_upload_progress(self, file_id: str) -> Optional[UploadProgress]:
        if file_id not in self._sessions:
            session = self.resume_upload_session(file_id)
            if not session:
                return None

        session = self._sessions[file_id]

        uploaded_chunks = sum(
            1 for c in session.chunks.values()
            if c.status == UploadStatus.UPLOADING or c.status == UploadStatus.COMPLETED
        )
        uploaded_size = sum(
            c.chunk_size for c in session.chunks.values()
            if c.status in (UploadStatus.UPLOADING, UploadStatus.COMPLETED)
        )

        progress_percentage = (uploaded_size / session.total_size * 100) if session.total_size > 0 else 0

        elapsed = time.time() - session.created_at
        speed = uploaded_size / elapsed if elapsed > 0 else 0
        remaining = (session.total_size - uploaded_size) / speed if speed > 0 else 0

        current_chunk = None
        for idx, c in session.chunks.items():
            if c.status == UploadStatus.UPLOADING:
                current_chunk = idx
                break

        return UploadProgress(
            file_id=file_id,
            file_name=session.file_name,
            total_size=session.total_size,
            uploaded_size=uploaded_size,
            total_chunks=session.total_chunks,
            uploaded_chunks=uploaded_chunks,
            progress_percentage=progress_percentage,
            status=session.status,
            speed_bytes_per_second=speed,
            estimated_remaining_seconds=remaining,
            current_chunk=current_chunk
        )

    def merge_chunks(self, file_id: str, output_path: str = None) -> str:
        if file_id not in self._sessions:
            session = self.resume_upload_session(file_id)
            if not session:
                raise ValueError(f"No upload session found for file_id: {file_id}")
        else:
            session = self._sessions[file_id]

        lock = self._upload_locks[file_id]

        with lock:
            output_file = output_path or session.file_path

            with open(output_file, 'wb') as out:
                for i in range(session.total_chunks):
                    chunk_file = self.temp_dir / f"{file_id}.{i}"

                    if not chunk_file.exists():
                        raise ValueError(f"Missing chunk {i} for file_id: {file_id}")

                    with open(chunk_file, 'rb') as chunk:
                        out.write(chunk.read())

                    os.remove(chunk_file)

            for i in range(session.total_chunks):
                if i in session.chunks:
                    session.chunks[i].status = UploadStatus.COMPLETED

            session.status = UploadStatus.COMPLETED
            session.updated_at = time.time()
            self._save_session(session)

            self._cleanup_temp_files(file_id)

        return output_file

    def pause_upload(self, file_id: str) -> bool:
        if file_id not in self._sessions:
            return False

        session = self._sessions[file_id]
        session.status = UploadStatus.PAUSED
        session.updated_at = time.time()
        self._save_session(session)

        if file_id in self._active_uploads:
            self._active_uploads[file_id].set()

        return True

    def cancel_upload(self, file_id: str) -> bool:
        if file_id not in self._sessions:
            return False

        session = self._sessions[file_id]
        session.status = UploadStatus.CANCELLED
        self._save_session(session)

        self._cleanup_temp_files(file_id)
        self._cleanup_session(file_id)

        return True

    def retry_failed_chunks(self, file_id: str) -> List[int]:
        if file_id not in self._sessions:
            return []

        session = self._sessions[file_id]
        failed_chunks = []

        for idx, chunk in session.chunks.items():
            if chunk.status == UploadStatus.FAILED:
                chunk.status = UploadStatus.PENDING
                failed_chunks.append(idx)
                session.updated_at = time.time()

        self._save_session(session)
        return failed_chunks

    def _save_session(self, session: UploadSession):
        session_file = self.sessions_dir / f"{session.file_id}.json"
        with open(session_file, 'w', encoding='utf-8') as f:
            json.dump(session.to_dict(), f, ensure_ascii=False, indent=2)

    def _load_sessions(self):
        for session_file in self.sessions_dir.glob("*.json"):
            try:
                with open(session_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)

                if time.time() - data.get('updated_at', 0) < self.SESSION_EXPIRY_SECONDS:
                    session = UploadSession.from_dict(data)
                    self._sessions[session.file_id] = session
                    self._upload_locks[session.file_id] = threading.Lock()
            except Exception:
                pass

    def _cleanup_temp_files(self, file_id: str):
        for chunk_file in self.temp_dir.glob(f"{file_id}.*"):
            try:
                os.remove(chunk_file)
            except Exception:
                pass

    def _cleanup_session(self, file_id: str):
        if file_id in self._sessions:
            del self._sessions[file_id]
        if file_id in self._upload_locks:
            del self._upload_locks[file_id]

        session_file = self.sessions_dir / f"{file_id}.json"
        if session_file.exists():
            try:
                os.remove(session_file)
            except Exception:
                pass

    def get_active_sessions(self) -> List[UploadSession]:
        return list(self._sessions.values())

    def get_pending_chunks(self, file_id: str) -> List[int]:
        if file_id not in self._sessions:
            return []

        session = self._sessions[file_id]
        return [
            idx for idx, chunk in session.chunks.items()
            if chunk.status in (UploadStatus.PENDING, UploadStatus.FAILED)
        ]

    def mark_chunk_completed(self, file_id: str, chunk_index: int):
        if file_id not in self._sessions:
            return

        session = self._sessions[file_id]
        if chunk_index in session.chunks:
            session.chunks[chunk_index].status = UploadStatus.COMPLETED
            session.updated_at = time.time()
            self._save_session(session)

    def is_upload_complete(self, file_id: str) -> bool:
        if file_id not in self._sessions:
            return False

        session = self._sessions[file_id]

        completed_chunks = sum(
            1 for c in session.chunks.values()
            if c.status == UploadStatus.COMPLETED
        )

        return completed_chunks == session.total_chunks


class ResumableFileUploader:
    def __init__(self, upload_dir: str, chunk_size: int = 5 * 1024 * 1024):
        self.uploader = ChunkedUploader(upload_dir, chunk_size)

    def upload(
        self,
        file_path: str,
        progress_callback: Optional[Callable[[UploadProgress], None]] = None,
        metadata: Dict[str, Any] = None
    ) -> str:
        file_size = os.path.getsize(file_path)
        file_name = os.path.basename(file_path)

        session = self.uploader.create_upload_session(file_name, file_size, metadata)

        with open(file_path, 'rb') as f:
            for chunk_index in range(session.total_chunks):
                chunk_data = f.read(self.uploader.chunk_size)

                self.uploader.upload_chunk(
                    session.file_id,
                    chunk_index,
                    chunk_data
                )

                progress = self.uploader.get_upload_progress(session.file_id)
                if progress_callback:
                    progress_callback(progress)

        return self.uploader.merge_chunks(session.file_id)

    def resume(
        self,
        file_id: str,
        progress_callback: Optional[Callable[[UploadProgress], None]] = None
    ) -> Optional[str]:
        session = self.uploader.resume_upload_session(file_id)
        if not session:
            return None

        pending_chunks = self.uploader.get_pending_chunks(file_id)

        if pending_chunks:
            temp_path = session.metadata.get('source_path')
            if not temp_path or not os.path.exists(temp_path):
                return None

            with open(temp_path, 'rb') as f:
                for chunk_index in pending_chunks:
                    f.seek(chunk_index * self.uploader.chunk_size)
                    chunk_data = f.read(self.uploader.chunk_size)

                    self.uploader.upload_chunk(
                        file_id,
                        chunk_index,
                        chunk_data
                    )

                    progress = self.uploader.get_upload_progress(file_id)
                    if progress_callback:
                        progress_callback(progress)

        if self.uploader.is_upload_complete(file_id):
            return self.uploader.merge_chunks(file_id)

        return None

    def get_upload_progress(self, file_id: str) -> Optional[UploadProgress]:
        return self.uploader.get_upload_progress(file_id)

    def pause_upload(self, file_id: str) -> bool:
        return self.uploader.pause_upload(file_id)

    def cancel_upload(self, file_id: str) -> bool:
        return self.uploader.cancel_upload(file_id)

    def get_active_uploads(self) -> List[UploadProgress]:
        return [
            self.uploader.get_upload_progress(s.file_id)
            for s in self.uploader.get_active_sessions()
            if self.uploader.get_upload_progress(s.file_id)
        ]