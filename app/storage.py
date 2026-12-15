"""
Uploaded document storage.

On Vercel (or anywhere a Blob store is configured) files go to a PRIVATE Vercel Blob store and are
streamed back only through the app, after the facility check. Locally they go to instance/uploads.
"""
import mimetypes
import os
import uuid

from flask import current_app, send_from_directory, Response, abort
from werkzeug.utils import secure_filename


def using_blob():
    return bool(os.environ.get("BLOB_READ_WRITE_TOKEN") or os.environ.get("BLOB_STORE_ID"))


def save(facility_id, upload):
    """Store an uploaded file; returns the name to keep in the database."""
    safe = secure_filename(upload.filename) or "file"
    name = f"{uuid.uuid4().hex[:10]}_{safe}"
    if using_blob():
        from vercel.blob import sync as blob
        data = upload.read()
        res = blob.put_blob(f"facilities/{facility_id}/{name}", data, access="private",
                            content_type=upload.mimetype or mimetypes.guess_type(safe)[0])
        return "blob:" + res.pathname
    folder = os.path.join(current_app.config["UPLOAD_FOLDER"], str(facility_id))
    os.makedirs(folder, exist_ok=True)
    upload.save(os.path.join(folder, name))
    return name


def display_name(stored):
    base = stored.rsplit("/", 1)[-1]
    return base[11:] if len(base) > 11 and base[10] == "_" else base


def serve(facility_id, stored):
    if stored.startswith("blob:"):
        pathname = stored[5:]
        if not pathname.startswith(f"facilities/{facility_id}/"):
            abort(404)
        from vercel.blob import sync as blob
        try:
            res = blob.get_blob(pathname, access="private")
        except blob.BlobNotFoundError:
            abort(404)
        ctype = res.metadata.content_type or "application/octet-stream"
        return Response(res.body, mimetype=ctype,
                        headers={"Content-Disposition": f'inline; filename="{display_name(stored)}"',
                                 "X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store"})
    return send_from_directory(os.path.join(current_app.config["UPLOAD_FOLDER"], str(facility_id)), stored)
