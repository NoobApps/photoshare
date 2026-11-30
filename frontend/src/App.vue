<script setup>
import { ref, onMounted, watch } from 'vue'

const token = ref(localStorage.getItem('ps_token') || '')
const currentUser = ref(null)
const authTab = ref('login')
const alertMsg = ref('')
const alertType = ref('info')

// Auth forms
const regForm = ref({ username: '', email: '', full_name: '', password: '' })
const loginForm = ref({ username: '', password: '' })

// Own info ("me" - view & edit)
const showMyInfo = ref(false)
const myInfoForm = ref({ full_name: '', bio: '' })
const savingMyInfo = ref(false)

// Public user profile by username (view only)
const viewedProfile = ref(null)
const loadingProfile = ref(false)
const togglingBan = ref(false)

// Upload form
const uploadFile = ref(null)
const uploadDesc = ref('')
const uploadTags = ref('')
const uploading = ref(false)

// Search & photos
const searchQuery = ref({ keyword: '', tag: '', sort_by: 'date', order: 'desc' })
const photos = ref([])

// Details modal / panel
const selectedPhoto = ref(null)
const photoComments = ref([])
const newComment = ref('')

// Current photo QR (always independent of transformation)
const showPhotoQr = ref(false)
const photoQrUrl = ref('')
const loadingPhotoQr = ref(false)

// Transformation (independent of QR button)
const transformPreset = ref('grayscale')
const transformResult = ref(null)
const transforming = ref(false)
const copied = ref(false)

function notify(msg, type = 'info') {
  alertMsg.value = msg
  alertType.value = type
}

function clearPhotoQrUrl() {
  if (photoQrUrl.value) {
    URL.revokeObjectURL(photoQrUrl.value)
    photoQrUrl.value = ''
  }
}

watch(selectedPhoto, () => {
  clearPhotoQrUrl()
  showPhotoQr.value = false
})

async function apiFetch(url, options = {}) {
  const headers = { ...(options.headers || {}) }
  if (token.value) {
    headers['Authorization'] = `Bearer ${token.value}`
  }
  const res = await fetch(url, { ...options, headers })
  if (res.status === 204) return null
  const data = await res.json().catch(() => ({}))
  if (!res.ok) {
    throw new Error(data.detail || `Request failed (${res.status})`)
  }
  return data
}

async function registerUser() {
  try {
    const payload = {
      username: regForm.value.username,
      email: regForm.value.email,
      full_name: regForm.value.full_name || null,
      password: regForm.value.password
    }
    const created = await apiFetch('/api/auth/register', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    })
    notify(`Registered "${created.username}" with role "${created.role}". Please log in.`, 'success')
    regForm.value = { username: '', email: '', full_name: '', password: '' }
    authTab.value = 'login'
  } catch (e) {
    notify(e.message, 'danger')
  }
}

async function loginUser() {
  try {
    const body = new URLSearchParams()
    body.append('username', loginForm.value.username)
    body.append('password', loginForm.value.password)

    const res = await apiFetch('/api/auth/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
      body
    })
    token.value = res.access_token
    localStorage.setItem('ps_token', res.access_token)
    loginForm.value = { username: '', password: '' }
    await loadSession()
    notify('Logged in successfully.', 'success')
  } catch (e) {
    notify(e.message, 'danger')
  }
}

async function logoutUser() {
  try {
    await apiFetch('/api/auth/logout', { method: 'POST' })
  } catch (_) {}
  clearPhotoQrUrl()
  token.value = ''
  currentUser.value = null
  photos.value = []
  selectedPhoto.value = null
  viewedProfile.value = null
  showMyInfo.value = false
  localStorage.removeItem('ps_token')
  notify('Logged out.', 'secondary')
}

async function loadSession() {
  if (!token.value) return
  try {
    currentUser.value = await apiFetch('/api/users/me')
    myInfoForm.value = {
      full_name: currentUser.value.full_name || '',
      bio: currentUser.value.bio || ''
    }
    await fetchPhotos()
  } catch (_) {
    token.value = ''
    currentUser.value = null
    localStorage.removeItem('ps_token')
  }
}

async function openMyInfo() {
  try {
    const me = await apiFetch('/api/users/me')
    currentUser.value = me
    myInfoForm.value = {
      full_name: me.full_name || '',
      bio: me.bio || ''
    }
    showMyInfo.value = true
  } catch (e) {
    notify(e.message, 'danger')
  }
}

async function saveMyInfo() {
  savingMyInfo.value = true
  try {
    const updated = await apiFetch('/api/users/me', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        full_name: myInfoForm.value.full_name || null,
        bio: myInfoForm.value.bio || null
      })
    })
    currentUser.value = updated
    myInfoForm.value = {
      full_name: updated.full_name || '',
      bio: updated.bio || ''
    }
    notify('Profile info updated.', 'success')
  } catch (e) {
    notify(e.message, 'danger')
  } finally {
    savingMyInfo.value = false
  }
}

async function openUserProfile(username) {
  if (!username) return
  loadingProfile.value = true
  try {
    viewedProfile.value = await apiFetch(`/api/users/${encodeURIComponent(username)}`)
  } catch (e) {
    notify(e.message, 'danger')
  } finally {
    loadingProfile.value = false
  }
}

async function toggleUserBan(username, nextActiveState) {
  if (!username) return
  togglingBan.value = true
  try {
    const updated = await apiFetch(
      `/api/users/${encodeURIComponent(username)}/ban?is_active=${nextActiveState}`,
      { method: 'PATCH' }
    )
    viewedProfile.value = {
      ...(viewedProfile.value || {}),
      username: updated.username,
      full_name: updated.full_name,
      bio: updated.bio,
      role: updated.role,
      created_at: updated.created_at,
      photos_count: updated.photos_count,
      is_active: updated.is_active
    }
    notify(
      nextActiveState ? `User @${username} unbanned.` : `User @${username} banned.`,
      nextActiveState ? 'success' : 'warning'
    )
  } catch (e) {
    notify(e.message, 'danger')
  } finally {
    togglingBan.value = false
  }
}

async function fetchPhotos() {
  try {
    const params = new URLSearchParams()
    if (searchQuery.value.keyword) params.append('keyword', searchQuery.value.keyword)
    if (searchQuery.value.tag) params.append('tag', searchQuery.value.tag)
    params.append('sort_by', searchQuery.value.sort_by)
    params.append('order', searchQuery.value.order)
    photos.value = await apiFetch(`/api/photos/search?${params.toString()}`)
  } catch (e) {
    notify(e.message, 'danger')
  }
}

function handleFileChange(e) {
  uploadFile.value = e.target.files[0] || null
}

async function submitUpload(e) {
  if (!uploadFile.value) return
  uploading.value = true
  try {
    const formData = new FormData()
    formData.append('file', uploadFile.value)
    if (uploadDesc.value) formData.append('description', uploadDesc.value)
    if (uploadTags.value) formData.append('tags', uploadTags.value)

    await apiFetch('/api/photos/', { method: 'POST', body: formData })
    uploadFile.value = null
    uploadDesc.value = ''
    uploadTags.value = ''
    e.target.reset()
    notify('Photo uploaded!', 'success')
    await loadSession()
  } catch (err) {
    notify(err.message, 'danger')
  } finally {
    uploading.value = false
  }
}

async function ratePhoto(photoId, score) {
  try {
    await apiFetch(`/api/ratings/photo/${photoId}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ score })
    })
    notify('Rating submitted!', 'success')
    await fetchPhotos()
  } catch (e) {
    notify(e.message, 'danger')
  }
}

async function deletePhoto(photoId) {
  if (!confirm('Delete this photo?')) return
  try {
    await apiFetch(`/api/photos/${photoId}`, { method: 'DELETE' })
    if (selectedPhoto.value?.id === photoId) selectedPhoto.value = null
    notify('Photo deleted.', 'info')
    await loadSession()
  } catch (e) {
    notify(e.message, 'danger')
  }
}

async function openDetails(photo) {
  selectedPhoto.value = photo
  transformResult.value = null
  copied.value = false
  try {
    photoComments.value = await apiFetch(`/api/comments/photo/${photo.id}`)
  } catch (e) {
    notify(e.message, 'danger')
  }
}

async function toggleCurrentPhotoQr() {
  if (!selectedPhoto.value) return
  if (showPhotoQr.value) {
    showPhotoQr.value = false
    return
  }

  if (!photoQrUrl.value) {
    loadingPhotoQr.value = true
    try {
      const headers = {}
      if (token.value) {
        headers['Authorization'] = `Bearer ${token.value}`
      }
      const res = await fetch(`/api/photos/${selectedPhoto.value.id}/qr`, { headers })
      if (!res.ok) {
        const errData = await res.json().catch(() => ({}))
        throw new Error(errData.detail || `Failed to load QR (${res.status})`)
      }
      const blob = await res.blob()
      photoQrUrl.value = URL.createObjectURL(blob)
    } catch (e) {
      notify(e.message, 'danger')
      return
    } finally {
      loadingPhotoQr.value = false
    }
  }

  showPhotoQr.value = true
}

async function addComment() {
  if (!newComment.value.trim() || !selectedPhoto.value) return
  try {
    await apiFetch(`/api/comments/photo/${selectedPhoto.value.id}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text: newComment.value })
    })
    newComment.value = ''
    photoComments.value = await apiFetch(`/api/comments/photo/${selectedPhoto.value.id}`)
  } catch (e) {
    notify(e.message, 'danger')
  }
}

async function deleteComment(commentId) {
  try {
    await apiFetch(`/api/comments/${commentId}`, { method: 'DELETE' })
    photoComments.value = await apiFetch(`/api/comments/photo/${selectedPhoto.value.id}`)
  } catch (e) {
    notify(e.message, 'danger')
  }
}

async function createTransform() {
  if (!selectedPhoto.value) return
  transforming.value = true
  try {
    transformResult.value = await apiFetch(`/api/photos/${selectedPhoto.value.id}/transform`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ preset: transformPreset.value })
    })
    copied.value = false
  } catch (e) {
    notify(e.message, 'danger')
  } finally {
    transforming.value = false
  }
}

function copyUrl(url) {
  navigator.clipboard.writeText(url)
  copied.value = true
  setTimeout(() => (copied.value = false), 2000)
}

onMounted(loadSession)
</script>

<template>
  <nav class="navbar navbar-dark bg-dark mb-4">
    <div class="container">
      <a class="navbar-brand fw-bold" href="#">PhotoShare (Vue 3)</a>
      <div class="d-flex align-items-center gap-2">
        <template v-if="currentUser">
          <span class="text-light small me-1">{{ currentUser.username }} ({{ currentUser.role }})</span>
          <button class="btn btn-outline-info btn-sm" @click="openMyInfo">My Info</button>
          <button class="btn btn-outline-light btn-sm" @click="logoutUser">Logout</button>
        </template>
        <span v-else class="text-light small">Guest</span>
        <a href="/docs" target="_blank" class="btn btn-outline-secondary btn-sm">Swagger</a>
      </div>
    </div>
  </nav>

  <div class="container pb-5">
    <div v-if="alertMsg" :class="`alert alert-${alertType} alert-dismissible fade show`">
      {{ alertMsg }}
      <button type="button" class="btn-close" @click="alertMsg = ''"></button>
    </div>

    <!-- Guest Auth View -->
    <div v-if="!currentUser" class="row justify-content-center">
      <div class="col-md-6">
        <div class="btn-group w-100 mb-3">
          <button
            type="button"
            class="btn"
            :class="authTab === 'login' ? 'btn-success' : 'btn-outline-success'"
            @click="authTab = 'login'"
          >Login</button>
          <button
            type="button"
            class="btn"
            :class="authTab === 'register' ? 'btn-primary' : 'btn-outline-primary'"
            @click="authTab = 'register'"
          >Register</button>
        </div>

        <div v-if="authTab === 'login'" class="card shadow-sm">
          <div class="card-header bg-success text-white">Login</div>
          <div class="card-body">
            <form @submit.prevent="loginUser">
              <div class="mb-2">
                <input v-model="loginForm.username" class="form-control" placeholder="Username" required />
              </div>
              <div class="mb-2">
                <input v-model="loginForm.password" type="password" class="form-control" placeholder="Password" required />
              </div>
              <button type="submit" class="btn btn-success w-100">Sign In</button>
            </form>
          </div>
        </div>

        <div v-else class="card shadow-sm">
          <div class="card-header bg-primary text-white">Register</div>
          <div class="card-body">
            <form @submit.prevent="registerUser">
              <div class="mb-2">
                <input v-model="regForm.username" class="form-control" placeholder="Username (min 3 chars)" required />
              </div>
              <div class="mb-2">
                <input v-model="regForm.email" type="email" class="form-control" placeholder="Email" required />
              </div>
              <div class="mb-2">
                <input v-model="regForm.full_name" class="form-control" placeholder="Full Name (optional)" />
              </div>
              <div class="mb-2">
                <input v-model="regForm.password" type="password" class="form-control" placeholder="Password (min 6 chars)" required />
              </div>
              <button type="submit" class="btn btn-primary w-100">Create Account</button>
            </form>
          </div>
        </div>
      </div>
    </div>

    <!-- Authenticated Workspace -->
    <template v-else>
      <!-- Own Info Panel (View & Edit: GET/PUT /api/users/me) -->
      <div v-if="showMyInfo" class="card shadow-sm mb-4 border-info">
        <div class="card-header bg-info text-dark d-flex justify-content-between align-items-center fw-bold">
          <span>My Account Info (@{{ currentUser.username }})</span>
          <button type="button" class="btn-close" @click="showMyInfo = false"></button>
        </div>
        <div class="card-body">
          <div class="row mb-3 small text-muted">
            <div class="col-md-4">Email: <b>{{ currentUser.email }}</b></div>
            <div class="col-md-4">Role: <span class="badge bg-dark text-light">{{ currentUser.role }}</span></div>
            <div class="col-md-4">Uploaded photos: <b>{{ currentUser.photos_count }}</b></div>
            <div class="col-md-6 mt-1">
              Registered: <b>{{ currentUser.created_at ? new Date(currentUser.created_at).toLocaleDateString() : '—' }}</b>
            </div>
            <div class="col-md-6 mt-1">
              Status: <b>{{ currentUser.is_active ? 'Active' : 'Inactive' }}</b>
            </div>
          </div>

          <form class="row g-2 align-items-end" @submit.prevent="saveMyInfo">
            <div class="col-md-5">
              <label class="form-label small fw-bold">Full Name</label>
              <input v-model="myInfoForm.full_name" class="form-control" placeholder="Your full name" />
            </div>
            <div class="col-md-5">
              <label class="form-label small fw-bold">Bio</label>
              <input v-model="myInfoForm.bio" class="form-control" placeholder="About yourself" />
            </div>
            <div class="col-md-2">
              <button type="submit" class="btn btn-primary w-100" :disabled="savingMyInfo">
                {{ savingMyInfo ? 'Saving...' : 'Save' }}
              </button>
            </div>
          </form>
        </div>
      </div>

      <!-- Public User Profile Card (Read-only by username: GET /api/users/{username}) -->
      <div v-if="viewedProfile || loadingProfile" class="card shadow-sm mb-4 border-secondary">
        <div class="card-header bg-light d-flex justify-content-between align-items-center fw-bold">
          <span>User Profile</span>
          <button type="button" class="btn-close" @click="viewedProfile = null"></button>
        </div>
        <div class="card-body">
          <div v-if="loadingProfile" class="text-muted small">Loading profile...</div>
          <div v-else-if="viewedProfile" class="row g-2 small align-items-center">
            <div class="col-md-3"><b>Username:</b> @{{ viewedProfile.username }}</div>
            <div class="col-md-3"><b>Name:</b> {{ viewedProfile.full_name || '—' }}</div>
            <div class="col-md-2">
              <b>Role:</b> <span class="badge bg-secondary">{{ viewedProfile.role }}</span>
            </div>
            <div class="col-md-2"><b>Photos:</b> {{ viewedProfile.photos_count }}</div>
            <div class="col-md-2">
              <b>Joined:</b> {{ viewedProfile.created_at ? new Date(viewedProfile.created_at).toLocaleDateString() : '—' }}
            </div>
            <div class="col-md-8 mt-1">
              <b>Bio:</b> {{ viewedProfile.bio || '—' }}
            </div>
            <div
              v-if="currentUser.role === 'admin' && viewedProfile.username !== currentUser.username && viewedProfile.is_active !== undefined"
              class="col-md-4 mt-1 text-md-end"
            >
              <button
                type="button"
                class="btn btn-sm"
                :class="viewedProfile.is_active ? 'btn-outline-danger' : 'btn-outline-success'"
                :disabled="togglingBan"
                @click="toggleUserBan(viewedProfile.username, !viewedProfile.is_active)"
              >
                {{ viewedProfile.is_active ? 'Ban User' : 'Unban User' }}
              </button>
            </div>
          </div>
        </div>
      </div>

      <div class="row mb-4">
        <div class="col-md-5 mb-3">
          <div class="card shadow-sm">
            <div class="card-header fw-bold">Upload Photo</div>
            <div class="card-body">
              <form @submit.prevent="submitUpload">
                <div class="mb-2">
                  <input type="file" class="form-control" accept="image/*" @change="handleFileChange" required />
                </div>
                <div class="mb-2">
                  <input v-model="uploadDesc" class="form-control" placeholder="Description" />
                </div>
                <div class="mb-2">
                  <input v-model="uploadTags" class="form-control" placeholder="Tags (comma-separated, max 5)" />
                </div>
                <button type="submit" class="btn btn-primary w-100" :disabled="uploading">
                  {{ uploading ? 'Uploading...' : 'Upload' }}
                </button>
              </form>
            </div>
          </div>
        </div>

        <div class="col-md-7 mb-3">
          <div class="card shadow-sm h-100">
            <div class="card-header fw-bold">Search & Filter</div>
            <div class="card-body">
              <form class="row g-2" @submit.prevent="fetchPhotos">
                <div class="col-md-6">
                  <input v-model="searchQuery.keyword" class="form-control" placeholder="Keyword in description" />
                </div>
                <div class="col-md-6">
                  <input v-model="searchQuery.tag" class="form-control" placeholder="Tag" />
                </div>
                <div class="col-md-4">
                  <select v-model="searchQuery.sort_by" class="form-select" @change="fetchPhotos">
                    <option value="date">Sort by Date</option>
                    <option value="rating">Sort by Rating</option>
                  </select>
                </div>
                <div class="col-md-4">
                  <select v-model="searchQuery.order" class="form-select" @change="fetchPhotos">
                    <option value="desc">Descending</option>
                    <option value="asc">Ascending</option>
                  </select>
                </div>
                <div class="col-md-4">
                  <button type="submit" class="btn btn-dark w-100">Search</button>
                </div>
              </form>
              <div class="mt-3 small text-muted">
                User: <b>{{ currentUser.username }}</b> |
                Role: <span class="badge bg-info text-dark">{{ currentUser.role }}</span> |
                Photos: <b>{{ currentUser.photos_count }}</b>
              </div>
            </div>
          </div>
        </div>
      </div>

      <!-- Photos Grid -->
      <h4 class="mb-3">Photos</h4>
      <div class="row">
        <div v-for="p in photos" :key="p.id" class="col-md-4 mb-4">
          <div class="card shadow-sm h-100">
            <img :src="p.url" class="card-img-top" style="height:220px;object-fit:cover;" alt="photo" />
            <div class="card-body d-flex flex-column">
              <div class="d-flex justify-content-between small text-muted mb-1">
                <button
                  type="button"
                  class="btn btn-link p-0 small text-decoration-none fw-semibold"
                  @click="openUserProfile(p.owner_username)"
                >@{{ p.owner_username }}</button>
                <span>{{ p.average_rating !== null ? `${p.average_rating} ★ (${p.ratings_count})` : 'No ratings' }}</span>
              </div>
              <p class="card-text">{{ p.description || 'No description' }}</p>
              <div class="mb-2">
                <span v-for="t in p.tags" :key="t.id" class="badge bg-secondary me-1">#{{ t.name }}</span>
              </div>
              <div class="mt-auto d-flex gap-1 flex-wrap">
                <button class="btn btn-sm btn-outline-primary" @click="openDetails(p)">Details</button>
                <button
                  v-if="p.owner_username !== currentUser.username"
                  class="btn btn-sm btn-outline-warning"
                  @click="ratePhoto(p.id, 5)"
                >5 ★</button>
                <button
                  v-if="p.owner_username === currentUser.username || currentUser.role === 'admin'"
                  class="btn btn-sm btn-outline-danger ms-auto"
                  @click="deletePhoto(p.id)"
                >Delete</button>
              </div>
            </div>
          </div>
        </div>
        <div v-if="!photos.length" class="col-12 text-muted">No photos found.</div>
      </div>

      <!-- Details / QR / Transformation / Comments Panel -->
      <div v-if="selectedPhoto" class="card shadow-sm mt-4">
        <div class="card-header d-flex justify-content-between align-items-center">
          <span>
            Photo #{{ selectedPhoto.id }} (
            <button
              type="button"
              class="btn btn-link p-0 align-baseline text-decoration-none"
              @click="openUserProfile(selectedPhoto.owner_username)"
            >@{{ selectedPhoto.owner_username }}</button>)
          </span>
          <div class="d-flex align-items-center gap-2">
            <button
              type="button"
              class="btn btn-sm btn-outline-secondary"
              :disabled="loadingPhotoQr"
              @click="toggleCurrentPhotoQr"
            >
              {{ loadingPhotoQr ? 'Loading QR...' : showPhotoQr ? 'Hide QR' : 'QR Code' }}
            </button>
            <button type="button" class="btn-close" @click="selectedPhoto = null"></button>
          </div>
        </div>

        <div class="card-body">
          <!-- QR for current photo (independent of transformation) -->
          <div v-if="showPhotoQr && photoQrUrl" class="p-3 border rounded bg-light text-center mb-3">
            <p class="small mb-2">
              QR Code for current photo: <a :href="selectedPhoto.url" target="_blank">Open original image</a>
            </p>
            <img :src="photoQrUrl" alt="Current Photo QR Code" style="width:160px;height:160px;" />
          </div>

          <!-- Transformation (independent of QR button) -->
          <h6>Cloudinary Transformation</h6>
          <div class="input-group mb-3">
            <select v-model="transformPreset" class="form-select">
              <option value="grayscale">Grayscale</option>
              <option value="sepia">Sepia</option>
              <option value="thumbnail_300">Thumbnail 300x300</option>
              <option value="avatar_circle">Avatar Circle</option>
              <option value="blur_light">Blur Light</option>
            </select>
            <button
              type="button"
              class="btn btn-dark"
              :disabled="transforming"
              @click="createTransform"
            >
              {{ transforming ? 'Transforming...' : 'Transform' }}
            </button>
          </div>

          <div v-if="transformResult" class="p-3 border rounded bg-light text-center mb-3">
            <p class="small mb-2">
              Preset <b>{{ transformResult.transformation_params }}</b>:
              <a :href="transformResult.transformed_url" target="_blank">Open transformed image</a>
            </p>
            <button
              type="button"
              class="btn btn-sm"
              :class="copied ? 'btn-success' : 'btn-outline-secondary'"
              @click="copyUrl(transformResult.transformed_url)"
            >
              {{ copied ? 'Copied!' : 'Copy Image URL' }}
            </button>
          </div>

          <hr />
          <h6>Comments</h6>
          <div class="mb-3">
            <div
              v-for="c in photoComments"
              :key="c.id"
              class="border rounded p-2 mb-2 d-flex justify-content-between align-items-center"
            >
              <div>
                <button
                  type="button"
                  class="btn btn-link p-0 align-baseline text-decoration-none fw-bold"
                  @click="openUserProfile(c.author_username)"
                >@{{ c.author_username }}</button>: {{ c.text }}
                <div class="text-muted small">{{ new Date(c.created_at).toLocaleString() }}</div>
              </div>
              <button
                v-if="currentUser.role === 'moderator' || currentUser.role === 'admin'"
                class="btn btn-sm btn-danger"
                @click="deleteComment(c.id)"
              >Delete</button>
            </div>
            <p v-if="!photoComments.length" class="text-muted small">No comments yet.</p>
          </div>

          <form class="d-flex gap-2" @submit.prevent="addComment">
            <input v-model="newComment" class="form-control" placeholder="Write a comment..." required />
            <button type="submit" class="btn btn-primary">Send</button>
          </form>
        </div>
      </div>
    </template>
  </div>
</template>