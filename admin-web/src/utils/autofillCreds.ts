const AUTOFILL_STORAGE_KEY = 'admin_autofill_cred'
const AUTOFILL_TTL_MS = 31 * 24 * 60 * 60 * 1000 // 31 days

interface StoredAutofillPayload {
  email: string
  passwordEnc: string
  expiresAt: number
}

export interface AutofillCredential {
  email: string
  password: string
  expiresAt: number
  daysRemaining: number
}

function encodeSecret(raw: string): string {
  try {
    return btoa(unescape(encodeURIComponent(raw)))
  } catch {
    return raw
  }
}

function decodeSecret(enc: string): string {
  try {
    return decodeURIComponent(escape(atob(enc)))
  } catch {
    return enc
  }
}

export function saveAutofillCred(email: string, password: string): void {
  if (!email || !password) return
  const payload: StoredAutofillPayload = {
    email: email.trim(),
    passwordEnc: encodeSecret(password),
    expiresAt: Date.now() + AUTOFILL_TTL_MS,
  }
  localStorage.setItem(AUTOFILL_STORAGE_KEY, JSON.stringify(payload))
}

export function getAutofillCred(): AutofillCredential | null {
  try {
    const raw = localStorage.getItem(AUTOFILL_STORAGE_KEY)
    if (!raw) return null
    const parsed = JSON.parse(raw) as StoredAutofillPayload
    if (!parsed?.email || !parsed?.passwordEnc || !parsed?.expiresAt) {
      localStorage.removeItem(AUTOFILL_STORAGE_KEY)
      return null
    }
    const remainingMs = parsed.expiresAt - Date.now()
    if (remainingMs <= 0) {
      localStorage.removeItem(AUTOFILL_STORAGE_KEY)
      return null
    }
    return {
      email: parsed.email,
      password: decodeSecret(parsed.passwordEnc),
      expiresAt: parsed.expiresAt,
      daysRemaining: Math.max(1, Math.ceil(remainingMs / (24 * 60 * 60 * 1000))),
    }
  } catch {
    localStorage.removeItem(AUTOFILL_STORAGE_KEY)
    return null
  }
}

export function clearAutofillCred(): void {
  localStorage.removeItem(AUTOFILL_STORAGE_KEY)
}
