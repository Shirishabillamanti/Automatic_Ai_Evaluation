import {
  createUserWithEmailAndPassword,
  signInWithEmailAndPassword,
  signOut,
  sendPasswordResetEmail,
  updateProfile,
} from 'firebase/auth';
import {
  doc,
  setDoc,
  getDoc,
  getDocs,
  collection,
  query,
  where,
  serverTimestamp,
} from 'firebase/firestore';
import { auth, db, isFirebaseConfigured } from './firebase';

/**
 * Demo accounts for quick verification (strictly Teacher and Student)
 */
export const DEMO_ACCOUNTS = [
  {
    role: 'teacher',
    label: 'Teacher (Faculty)',
    email: 'teacher@smarteval.edu',
    password: 'Password@123',
    badge: 'Active Evaluator',
  },
  {
    role: 'student',
    label: 'Student (Learner)',
    email: 'student@smarteval.edu',
    password: 'Password@123',
    badge: 'Active Student',
  },
];

const DEFAULT_USERS_SEED = {
  'teacher@smarteval.edu': {
    password: 'Password@123',
    profile: {
      uid: 'demo_teacher_01',
      fullName: 'Dr. Sarah Connor',
      email: 'teacher@smarteval.edu',
      username: 'sarah_faculty',
      role: 'teacher',
      accountStatus: 'active',
      createdAt: '2026-01-01T00:00:00.000Z',
      updatedAt: '2026-01-01T00:00:00.000Z',
    },
  },
  'student@smarteval.edu': {
    password: 'Password@123',
    profile: {
      uid: 'demo_student_01',
      fullName: 'Alex Morgan',
      email: 'student@smarteval.edu',
      username: 'alex_student',
      role: 'student',
      accountStatus: 'active',
      createdAt: '2026-01-01T00:00:00.000Z',
      updatedAt: '2026-01-01T00:00:00.000Z',
    },
  },
};

/**
 * Local persistent store helpers for when live Firebase keys are not in .env.
 */
const getLocalUsers = () => {
  try {
    const raw = localStorage.getItem('smarteval_users_db');
    if (!raw) {
      localStorage.setItem('smarteval_users_db', JSON.stringify(DEFAULT_USERS_SEED));
      return { ...DEFAULT_USERS_SEED };
    }
    const parsed = JSON.parse(raw);
    let needsResave = false;
    for (const email in DEFAULT_USERS_SEED) {
      if (!parsed[email]) {
        parsed[email] = DEFAULT_USERS_SEED[email];
        needsResave = true;
      }
    }
    if (needsResave) {
      localStorage.setItem('smarteval_users_db', JSON.stringify(parsed));
    }
    return parsed;
  } catch {
    return { ...DEFAULT_USERS_SEED };
  }
};

const saveLocalUsers = (users) => {
  try {
    localStorage.setItem('smarteval_users_db', JSON.stringify(users));
  } catch (err) {
    console.error('[SmartEval] Storage error:', err);
  }
};

const getLocalSession = () => {
  try {
    return JSON.parse(localStorage.getItem('smarteval_session') || 'null');
  } catch {
    return null;
  }
};

const setLocalSession = (session) => {
  try {
    if (session) {
      localStorage.setItem('smarteval_session', JSON.stringify(session));
    } else {
      localStorage.removeItem('smarteval_session');
    }
  } catch (err) {
    console.error('[SmartEval] Session storage error:', err);
  }
};

/**
 * Formats Firebase error codes into user-friendly messages.
 */
export const formatFirebaseError = (error) => {
  const code = error?.code || '';
  switch (code) {
    case 'auth/invalid-email':
      return 'The email address is invalid. Please check and try again.';
    case 'auth/user-disabled':
      return 'This user account has been disabled. Please contact support.';
    case 'auth/user-not-found':
      return 'No account found with this email address. Please create an account.';
    case 'auth/wrong-password':
    case 'auth/invalid-credential':
      return 'Credentials mismatch: Incorrect email or password. Please verify and try again.';
    case 'auth/email-already-in-use':
      return 'An account with this email address already exists. Try signing in.';
    case 'auth/weak-password':
      return 'Password is too weak. Please use at least 6 characters.';
    case 'auth/operation-not-allowed':
      return 'Email/Password sign-in is disabled in Firebase Console. Please enable it in Authentication > Sign-in method.';
    case 'auth/network-request-failed':
      return 'Network connection error. Please verify your internet connection.';
    case 'auth/too-many-requests':
      return 'Too many unsuccessful attempts. Access temporarily restricted. Try again later.';
    case 'permission-denied':
      return 'Access denied by Cloud Firestore security rules.';
    default:
      return error?.message || 'An unexpected authentication error occurred.';
  }
};

/**
 * Register new user with Firebase Authentication and save profile to Cloud Firestore.
 * Both Student and Teacher roles are directly active upon registration.
 * Persists locally first so role is never lost if Firestore rules block writes.
 * @param {Object} data - { fullName, email, username, password, role }
 */
export const registerWithEmail = async ({ fullName, email, username, password, role }) => {
  const canonicalRole = (role === 'teacher' || role === 'teacher_admin') ? 'teacher' : 'student';
  const normalizedEmail = email.trim().toLowerCase();
  const accountStatus = 'active';

  // 1. Check if user already exists locally
  const users = getLocalUsers();
  if (users[normalizedEmail]) {
    throw new Error('An account with this email address already exists. Try signing in.');
  }

  const uid = 'smarteval_' + Math.random().toString(36).substring(2, 10);
  const userProfile = {
    uid,
    fullName: fullName.trim(),
    email: normalizedEmail,
    username: username.trim().toLowerCase(),
    role: canonicalRole,
    accountStatus,
    createdAt: new Date().toISOString(),
    updatedAt: new Date().toISOString(),
  };

  // Always persist profile to local user database
  users[normalizedEmail] = {
    password,
    profile: userProfile,
  };
  saveLocalUsers(users);

  // 2. LIVE FIREBASE AUTH & FIRESTORE MODE (if configured)
  if (isFirebaseConfigured && auth) {
    try {
      const userCredential = await createUserWithEmailAndPassword(auth, normalizedEmail, password);
      const user = userCredential.user;

      try {
        await updateProfile(user, { displayName: fullName.trim() });
      } catch (e) {
        console.warn('[SmartEval] Firebase updateProfile note:', e.message);
      }

      // Update local cache with Firebase generated UID
      userProfile.uid = user.uid;
      users[normalizedEmail].profile.uid = user.uid;
      saveLocalUsers(users);

      // Attempt Firestore write (do not break registration if rules block it)
      if (db) {
        try {
          const userDocRef = doc(db, 'users', user.uid);
          await setDoc(userDocRef, {
            ...userProfile,
            createdAt: serverTimestamp(),
            updatedAt: serverTimestamp(),
          });
        } catch (fsErr) {
          console.warn('[SmartEval] Firestore setDoc note (local role preserved):', fsErr.message);
        }
      }

      // Ensure user is signed out so they can log in explicitly
      try {
        await signOut(auth);
      } catch (signOutError) {
        console.warn('[SmartEval] Sign-out after registration warning:', signOutError);
      }

      return {
        user: {
          uid: user.uid,
          email: normalizedEmail,
          displayName: fullName.trim(),
        },
        profile: userProfile,
      };
    } catch (firebaseError) {
      if (firebaseError.code === 'auth/email-already-in-use') {
        throw firebaseError;
      }
      console.warn('[SmartEval] Firebase Auth error during registration, fallback to local store:', firebaseError.message);
    }
  }

  return {
    user: {
      uid,
      email: normalizedEmail,
      displayName: fullName.trim(),
    },
    profile: userProfile,
  };
};

/**
 * Sign in existing user with email and password and fetch their profile.
 * Supports demo accounts, live Firebase Auth, and local persistent storage.
 * Enforces that the role selected by the user on the login form is applied.
 * @param {Object} credentials - { email, password, role }
 */
export const loginWithEmail = async ({ email, password, role }) => {
  const normalizedEmail = email.trim().toLowerCase();
  const selectedRole = (role === 'teacher' || role === 'teacher_admin') ? 'teacher' : 'student';

  // 1. FAST PATH: Check local/demo accounts (e.g. teacher@smarteval.edu or locally registered)
  const users = getLocalUsers();
  const localRecord = users[normalizedEmail];

  if (localRecord && localRecord.password === password) {
    if (localRecord.profile.accountStatus === 'disabled') {
      throw new Error('This user account has been disabled. Access denied.');
    }

    const updatedProfile = {
      ...localRecord.profile,
      role: selectedRole,
    };
    localRecord.profile = updatedProfile;
    users[normalizedEmail] = localRecord;
    saveLocalUsers(users);

    const sessionUser = {
      uid: updatedProfile.uid,
      email: updatedProfile.email,
      displayName: updatedProfile.fullName,
    };
    setLocalSession({ user: sessionUser, profile: updatedProfile });

    return {
      user: sessionUser,
      profile: updatedProfile,
    };
  }

  // 2. LIVE FIREBASE AUTH & FIRESTORE MODE
  if (isFirebaseConfigured && auth) {
    try {
      const userCredential = await signInWithEmailAndPassword(auth, normalizedEmail, password);
      const user = userCredential.user;

      let profile = null;

      // Attempt to load profile from Firestore
      if (db) {
        try {
          const userDocRef = doc(db, 'users', user.uid);
          const userDocSnap = await getDoc(userDocRef);
          if (userDocSnap.exists()) {
            profile = userDocSnap.data();
          }
        } catch (fsErr) {
          console.warn('[SmartEval] Firestore getDoc note:', fsErr.message);
        }
      }

      // If Firestore profile unavailable, check local cached users
      if (!profile) {
        for (const e in users) {
          if (users[e]?.profile?.email === normalizedEmail || users[e]?.profile?.uid === user.uid) {
            profile = users[e].profile;
            break;
          }
        }
      }

      // Assign the explicitly selected role from the login form
      if (profile) {
        profile = {
          ...profile,
          role: selectedRole,
        };
        if (db) {
          try {
            const userDocRef = doc(db, 'users', user.uid);
            await setDoc(userDocRef, { role: selectedRole }, { merge: true });
          } catch (fsErr) {
            console.warn('[SmartEval] Firestore sync role note:', fsErr.message);
          }
        }
      } else {
        profile = {
          uid: user.uid,
          fullName: user.displayName || normalizedEmail.split('@')[0],
          email: user.email,
          username: user.email?.split('@')[0] || 'user',
          role: selectedRole,
          accountStatus: 'active',
          createdAt: new Date().toISOString(),
          updatedAt: new Date().toISOString(),
        };
      }

      // Cache for subsequent requests
      users[normalizedEmail] = {
        password: users[normalizedEmail]?.password || '',
        profile,
      };
      saveLocalUsers(users);

      if (profile.accountStatus === 'disabled') {
        await signOut(auth);
        throw new Error('This user account has been disabled. Access denied.');
      }

      const sessionUser = {
        uid: user.uid,
        email: user.email,
        displayName: profile.fullName || user.displayName,
      };
      setLocalSession({ user: sessionUser, profile });

      return { user: sessionUser, profile };
    } catch (fbErr) {
      // If Firebase failed, but password was correct in local database
      if (localRecord && localRecord.password === password) {
        const updatedProfile = {
          ...localRecord.profile,
          role: selectedRole,
        };
        localRecord.profile = updatedProfile;
        users[normalizedEmail] = localRecord;
        saveLocalUsers(users);

        const sessionUser = {
          uid: updatedProfile.uid,
          email: updatedProfile.email,
          displayName: updatedProfile.fullName,
        };
        setLocalSession({ user: sessionUser, profile: updatedProfile });
        return { user: sessionUser, profile: updatedProfile };
      }

      throw fbErr;
    }
  }

  // 3. PURE LOCAL PERSISTENT STORE (when Firebase is not configured)
  if (!localRecord) {
    throw new Error('No account found with this email address. Please verify or register.');
  }

  if (localRecord.password !== password) {
    throw new Error('Incorrect password for this account. Please verify your credentials.');
  }

  if (localRecord.profile.accountStatus === 'disabled') {
    throw new Error('This user account has been disabled. Access denied.');
  }

  const updatedProfile = {
    ...localRecord.profile,
    role: selectedRole,
  };
  localRecord.profile = updatedProfile;
  users[normalizedEmail] = localRecord;
  saveLocalUsers(users);

  const sessionUser = {
    uid: updatedProfile.uid,
    email: updatedProfile.email,
    displayName: updatedProfile.fullName,
  };
  setLocalSession({ user: sessionUser, profile: updatedProfile });

  return {
    user: sessionUser,
    profile: updatedProfile,
  };
};

/**
 * Sign out current authenticated user.
 */
export const logoutUser = async () => {
  if (auth) {
    try {
      await signOut(auth);
    } catch (e) {
      console.warn('Firebase signout note:', e);
    }
  }
  setLocalSession(null);
  return { success: true };
};

/**
 * Send password reset email.
 * @param {string} email
 */
export const resetUserPassword = async (email) => {
  const normalizedEmail = email.trim().toLowerCase();
  if (isFirebaseConfigured && auth) {
    try {
      await sendPasswordResetEmail(auth, normalizedEmail);
      return { success: true };
    } catch (fbErr) {
      console.warn('[SmartEval] Firebase sendPasswordResetEmail note:', fbErr.message);
      const users = getLocalUsers();
      if (users[normalizedEmail]) {
        return { success: true };
      }
      throw fbErr;
    }
  }

  const users = getLocalUsers();
  if (!users[normalizedEmail]) {
    throw new Error('No registered account found with this email address.');
  }
  return { success: true };
};

/**
 * Fetch fresh user profile by UID.
 * Robust fallback to local cache if Firestore is restricted.
 * @param {string} uid
 */
export const getUserProfile = async (uid) => {
  if (!uid) return null;

  if (isFirebaseConfigured && db) {
    try {
      const userDocRef = doc(db, 'users', uid);
      const userDocSnap = await getDoc(userDocRef);
      if (userDocSnap.exists()) {
        const data = userDocSnap.data();
        if (data && data.role) return data;
      }
    } catch (err) {
      console.warn('[SmartEval] Firestore getUserProfile note (reading cache):', err.message);
    }
  }

  const session = getLocalSession();
  if (session && session.profile && session.profile.uid === uid) {
    return session.profile;
  }

  const users = getLocalUsers();
  for (const email in users) {
    if (users[email]?.profile?.uid === uid) {
      return users[email].profile;
    }
  }

  return null;
};

/**
 * Get active session if in local mode
 */
export const getActiveLocalSession = () => {
  return getLocalSession();
};

/**
 * Fetch registered students for teacher dashboard
 */
export const getStudentsList = async () => {
  if (isFirebaseConfigured && db) {
    try {
      const q = query(collection(db, 'users'), where('role', '==', 'student'));
      const snapshot = await getDocs(q);
      const list = [];
      snapshot.forEach((docSnap) => {
        list.push(docSnap.data());
      });
      return list;
    } catch (err) {
      console.warn('Failed to query Firestore students:', err.message);
    }
  }

  const users = getLocalUsers();
  const list = [];
  for (const email in users) {
    const profile = users[email]?.profile;
    if (profile && profile.role === 'student') {
      list.push(profile);
    }
  }
  return list;
};

export default {
  registerWithEmail,
  loginWithEmail,
  logoutUser,
  resetUserPassword,
  getUserProfile,
  getStudentsList,
  DEMO_ACCOUNTS,
};
