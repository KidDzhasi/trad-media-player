package io.trad.mediaplayer.core

import android.content.ContentUris
import android.content.Context
import android.graphics.Bitmap
import android.media.MediaMetadataRetriever
import android.net.Uri
import android.os.Build
import android.provider.MediaStore
import android.util.Size
import java.io.File
import java.io.FileOutputStream

object TradMediaScanner {

    fun scanAll(context: Context): Pair<List<TradMediaItem>, List<TradMediaItem>> {
        return scanAudio(context) to scanVideos(context)
    }

    private fun scanAudio(context: Context): List<TradMediaItem> {
        val result = mutableListOf<TradMediaItem>()
        val coversDir = File(context.cacheDir, "covers").apply { mkdirs() }
        val projection = arrayOf(
            MediaStore.Audio.Media._ID,
            MediaStore.Audio.Media.TITLE,
            MediaStore.Audio.Media.ARTIST,
            MediaStore.Audio.Media.ALBUM,
            MediaStore.Audio.Media.ALBUM_ID,
            MediaStore.Audio.Media.DURATION,
            MediaStore.Audio.Media.DATA,
            MediaStore.Audio.Media.MIME_TYPE,
            MediaStore.Audio.Media.SIZE,
            MediaStore.Audio.Media.DATE_ADDED,
            MediaStore.Audio.Media.YEAR
        )
        val selection = "${MediaStore.Audio.Media.IS_MUSIC} != 0 OR ${MediaStore.Audio.Media.DURATION} > 15000"
        val sortOrder = "${MediaStore.Audio.Media.TITLE} ASC"

        try {
            context.contentResolver.query(
                MediaStore.Audio.Media.EXTERNAL_CONTENT_URI,
                projection,
                selection,
                null,
                sortOrder
            )?.use { cursor ->
                val idCol = cursor.getColumnIndexOrThrow(MediaStore.Audio.Media._ID)
                val titleCol = cursor.getColumnIndexOrThrow(MediaStore.Audio.Media.TITLE)
                val artistCol = cursor.getColumnIndexOrThrow(MediaStore.Audio.Media.ARTIST)
                val albumCol = cursor.getColumnIndexOrThrow(MediaStore.Audio.Media.ALBUM)
                val albumIdCol = cursor.getColumnIndexOrThrow(MediaStore.Audio.Media.ALBUM_ID)
                val durCol = cursor.getColumnIndexOrThrow(MediaStore.Audio.Media.DURATION)
                val dataCol = cursor.getColumnIndex(MediaStore.Audio.Media.DATA)
                val mimeCol = cursor.getColumnIndex(MediaStore.Audio.Media.MIME_TYPE)
                val sizeCol = cursor.getColumnIndex(MediaStore.Audio.Media.SIZE)
                val addedCol = cursor.getColumnIndex(MediaStore.Audio.Media.DATE_ADDED)
                val yearCol = cursor.getColumnIndex(MediaStore.Audio.Media.YEAR)

                while (cursor.moveToNext()) {
                    val id = cursor.getLong(idCol)
                    val uri = ContentUris.withAppendedId(MediaStore.Audio.Media.EXTERNAL_CONTENT_URI, id)
                    val path = if (dataCol >= 0) cursor.getString(dataCol) ?: "" else ""
                    val folder = if (path.isNotEmpty()) File(path).parent ?: "Music" else "Music"
                    val albumId = cursor.getLong(albumIdCol)
                    val coverPath = cacheCoverArt(context, uri, albumId, coversDir)

                    result.add(
                        TradMediaItem(
                            id = "a_$id",
                            uri = uri.toString(),
                            path = path,
                            folder = folder,
                            mediaType = "audio",
                            title = cursor.getString(titleCol)?.takeIf { it.isNotBlank() } ?: "Unknown Track",
                            artist = cursor.getString(artistCol)?.takeIf { it.isNotBlank() && it != "<unknown>" } ?: "Unknown Artist",
                            album = cursor.getString(albumCol)?.takeIf { it.isNotBlank() && it != "<unknown>" } ?: "Unknown Album",
                            durationMs = cursor.getLong(durCol),
                            mimeType = if (mimeCol >= 0) cursor.getString(mimeCol) ?: "audio/mpeg" else "audio/mpeg",
                            sizeBytes = if (sizeCol >= 0) cursor.getLong(sizeCol) else 0L,
                            dateAdded = if (addedCol >= 0) cursor.getLong(addedCol) else 0L,
                            year = if (yearCol >= 0) cursor.getInt(yearCol).takeIf { it > 0 }?.toString() ?: "" else "",
                            coverPath = coverPath
                        )
                    )
                }
            }
        } catch (_: Exception) {
        }
        return result
    }

    private fun scanVideos(context: Context): List<TradMediaItem> {
        val result = mutableListOf<TradMediaItem>()
        val thumbsDir = File(context.cacheDir, "thumbs").apply { mkdirs() }
        val projection = arrayOf(
            MediaStore.Video.Media._ID,
            MediaStore.Video.Media.TITLE,
            MediaStore.Video.Media.DURATION,
            MediaStore.Video.Media.DATA,
            MediaStore.Video.Media.MIME_TYPE,
            MediaStore.Video.Media.SIZE,
            MediaStore.Video.Media.DATE_ADDED,
            MediaStore.Video.Media.WIDTH,
            MediaStore.Video.Media.HEIGHT
        )
        val sortOrder = "${MediaStore.Video.Media.DATE_ADDED} DESC"

        try {
            context.contentResolver.query(
                MediaStore.Video.Media.EXTERNAL_CONTENT_URI,
                projection,
                null,
                null,
                sortOrder
            )?.use { cursor ->
                val idCol = cursor.getColumnIndexOrThrow(MediaStore.Video.Media._ID)
                val titleCol = cursor.getColumnIndexOrThrow(MediaStore.Video.Media.TITLE)
                val durCol = cursor.getColumnIndexOrThrow(MediaStore.Video.Media.DURATION)
                val dataCol = cursor.getColumnIndex(MediaStore.Video.Media.DATA)
                val mimeCol = cursor.getColumnIndex(MediaStore.Video.Media.MIME_TYPE)
                val sizeCol = cursor.getColumnIndex(MediaStore.Video.Media.SIZE)
                val addedCol = cursor.getColumnIndex(MediaStore.Video.Media.DATE_ADDED)
                val wCol = cursor.getColumnIndex(MediaStore.Video.Media.WIDTH)
                val hCol = cursor.getColumnIndex(MediaStore.Video.Media.HEIGHT)

                while (cursor.moveToNext()) {
                    val id = cursor.getLong(idCol)
                    val uri = ContentUris.withAppendedId(MediaStore.Video.Media.EXTERNAL_CONTENT_URI, id)
                    val path = if (dataCol >= 0) cursor.getString(dataCol) ?: "" else ""
                    val folder = if (path.isNotEmpty()) File(path).parent ?: "Videos" else "Videos"
                    val thumbPath = cacheVideoThumb(context, uri, id, thumbsDir)

                    result.add(
                        TradMediaItem(
                            id = "v_$id",
                            uri = uri.toString(),
                            path = path,
                            folder = folder,
                            mediaType = "video",
                            title = cursor.getString(titleCol)?.takeIf { it.isNotBlank() } ?: "Video",
                            artist = File(folder).name.ifBlank { "Videos" },
                            album = "Videos",
                            durationMs = cursor.getLong(durCol),
                            mimeType = if (mimeCol >= 0) cursor.getString(mimeCol) ?: "video/mp4" else "video/mp4",
                            sizeBytes = if (sizeCol >= 0) cursor.getLong(sizeCol) else 0L,
                            dateAdded = if (addedCol >= 0) cursor.getLong(addedCol) else 0L,
                            coverPath = thumbPath,
                            width = if (wCol >= 0) cursor.getInt(wCol) else 0,
                            height = if (hCol >= 0) cursor.getInt(hCol) else 0
                        )
                    )
                }
            }
        } catch (_: Exception) {
        }
        return result
    }

    private fun cacheCoverArt(context: Context, uri: Uri, albumId: Long, dir: File): String? {
        val outFile = File(dir, "alb_$albumId.jpg")
        if (outFile.exists() && outFile.length() > 100) return outFile.absolutePath
        try {
            val bmp: Bitmap? = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                try { context.contentResolver.loadThumbnail(uri, Size(400, 400), null) } catch (_: Exception) { null }
            } else null
            if (bmp != null) {
                FileOutputStream(outFile).use { bmp.compress(Bitmap.CompressFormat.JPEG, 86, it) }
                bmp.recycle()
                return outFile.absolutePath
            }
        } catch (_: Exception) {}
        return null
    }

    private fun cacheVideoThumb(context: Context, uri: Uri, videoId: Long, dir: File): String? {
        val outFile = File(dir, "vid_$videoId.jpg")
        if (outFile.exists() && outFile.length() > 100) return outFile.absolutePath
        try {
            val bmp: Bitmap? = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                try { context.contentResolver.loadThumbnail(uri, Size(480, 270), null) } catch (_: Exception) { null }
            } else {
                val mmr = MediaMetadataRetriever()
                try {
                    mmr.setDataSource(context, uri)
                    mmr.getFrameAtTime(1_000_000L)
                } finally {
                    mmr.release()
                }
            }
            if (bmp != null) {
                FileOutputStream(outFile).use { bmp.compress(Bitmap.CompressFormat.JPEG, 82, it) }
                bmp.recycle()
                return outFile.absolutePath
            }
        } catch (_: Exception) {}
        return null
    }
}
