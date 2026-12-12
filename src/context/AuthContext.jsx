import React, { createContext, useState, useEffect, useRef } from 'react';
import { onAuthStateChanged, signOut } from 'firebase/auth';
import { auth, isFirebaseConfigured } from '../firebase/firebase';
import {
  registerWithEmail,
  loginWithEmail,
  logoutUser,
  resetUserPassword,
  getUserProfile,
  getActiveLocalSession,
  getStudentsList,
  formatFirebaseError,
} from '../firebase/authService';

const AuthContext = createContext(null);

export const AuthProvider = ({ children }) => {
  const initialSession = (!isFirebaseConfigured || !auth) ? getActiveLocalSession() : null;
  const [currentUser, setCurrentUser] = useState(() => initialSession?.user || null);
  const [userProfile, setUserProfile] = useState(() => initialSession?.profile || null);
  const [loading, setLoading] = useState(() => Boolean(isFirebaseConfigured && auth));
  const [authError, setAuthError] = useState(null);

  const authSequenceRef = useRef(0);
  const isRegisteringRef = useRef(false);

  // Subscribe to Firebase Authentication state changes or restore local session
  useEffect(() => {
    if (!isFirebaseConfigured || !auth) {
      return;
    }

    const unsubscribe = onAuthStateChanged(auth, async (firebaseUser) => {
      const currentSeq = ++authSequenceRef.current;

      // When registration is in progress, do not auto-authenticate or populate user state
      if (isRegisteringRef.current) {
        return;
      }

      setLoading(true);
      if (firebaseUser) {
        try {
          const localSession = getActiveLocalSession();
          let profile = null;

          // Always prioritize active local session profile containing the user's chosen role
          if (localSession?.user?.uid === firebaseUser.uid || localSession?.profile?.email === firebaseUser.email) {
            profile = localSession.profile;
          }

          if (!profile) {
            profile = await getUserProfile(firebaseUser.uid);
          }

          if (!profile) {
            const role = firebaseUser.email?.toLowerCase().includes('teacher') ? 'teacher' : 'student';
            profile = {
              uid: firebaseUser.uid,
              fullName: firebaseUser.displayName || firebaseUser.email?.split('@')[0],
              email: firebaseUser.email,
              username: firebaseUser.email?.split('@')[0],
              role,
              accountStatus: 'active',
            };
          }
          if (currentSeq !== authSequenceRef.current || isRegisteringRef.current) return;
          setUserProfile(profile);
          setCurrentUser(firebaseUser);
        } catch (error) {
          if (currentSeq !== authSequenceRef.current || isRegisteringRef.current) return;
          console.error('[SmartEval] Failed to fetch Firestore user profile, using fallback:', error);
          const localSession = getActiveLocalSession();
          const role = localSession?.profile?.role || (firebaseUser.email?.toLowerCase().includes('teacher') ? 'teacher' : 'student');
          setUserProfile({
            uid: firebaseUser.uid,
            fullName: firebaseUser.displayName || 'User',
            email: firebaseUser.email,
            role,
            accountStatus: 'active',
          });
          setCurrentUser(firebaseUser);
        }
      } else {
        if (currentSeq !== authSequenceRef.current || isRegisteringRef.current) return;
        setCurrentUser(null);
        setUserProfile(null);
      }
      setLoading(false);
    });

    return () => unsubscribe();
  }, []);

  /**
   * Log in user using Firebase Authentication or local persistence.
   * @param {Object} credentials - { email, password, role }
   */
  const login = async ({ email, password, role }) => {
    setLoading(true);
    setAuthError(null);
    try {
      const { user, profile } = await loginWithEmail({ email, password, role });
      setCurrentUser(user);
      setUserProfile(profile);
      return {
        success: true,
        user,
        profile,
        commitSession: () => {
          setCurrentUser(user);
          setUserProfile(profile);
        },
      };
    } catch (error) {
      const formatted = formatFirebaseError(error);
      setAuthError(formatted);
      return { success: false, error: formatted };
    } finally {
      setLoading(false);
    }
  };

  /**
   * Register new user with Firebase Auth and save Firestore profile.
   * Ensures the session remains signed out so the user must log in explicitly.
   * @param {Object} userData - { fullName, email, username, password, role }
   */
  const register = async (userData) => {
    isRegisteringRef.current = true;
    setLoading(true);
    setAuthError(null);
    try {
      const { user, profile } = await registerWithEmail(userData);

      // Explicitly ensure user is signed out from Firebase Auth so they are not auto-logged in
      if (auth && auth.currentUser) {
        try {
          await signOut(auth);
        } catch (signOutErr) {
          console.warn('[SmartEval] Sign-out post-registration note:', signOutErr);
        }
      }

      // Ensure user session remains empty until explicit sign-in
      setCurrentUser(null);
      setUserProfile(null);

      return {
        success: true,
        user,
        profile,
      };
    } catch (error) {
      const formatted = formatFirebaseError(error);
      setAuthError(formatted);
      return { success: false, error: formatted };
    } finally {
      isRegisteringRef.current = false;
      setLoading(false);
    }
  };

  /**
   * Send password reset email via Firebase Auth
   * @param {string} email
   */
  const forgotPassword = async (email) => {
    setLoading(true);
    setAuthError(null);
    try {
      await resetUserPassword(email);
      return { success: true };
    } catch (error) {
      const formatted = formatFirebaseError(error);
      setAuthError(formatted);
      return { success: false, error: formatted };
    } finally {
      setLoading(false);
    }
  };

  /**
   * Log out current user from Firebase Auth
   */
  const logout = async () => {
    setLoading(true);
    try {
      await logoutUser();
      setCurrentUser(null);
      setUserProfile(null);
      setAuthError(null);
      return { success: true };
    } catch (error) {
      const formatted = formatFirebaseError(error);
      setAuthError(formatted);
      return { success: false, error: formatted };
    } finally {
      setLoading(false);
    }
  };

  /**
   * Manually reload the user profile from Firestore
   */
  const refreshProfile = async () => {
    if (currentUser) {
      try {
        const profile = await getUserProfile(currentUser.uid);
        if (profile) {
          setUserProfile(profile);
        }
        return profile;
      } catch (err) {
        console.error('Failed to refresh profile:', err);
      }
    }
    return null;
  };

  /**
   * Fetch registered students for Teacher Dashboard
   */
  const fetchStudents = async () => {
    return getStudentsList();
  };

  const clearError = () => setAuthError(null);

  const isTeacher = userProfile?.role === 'teacher' || userProfile?.role === 'teacher_admin';
  const isStudent = userProfile?.role === 'student';

  const value = {
    currentUser,
    userProfile,
    isAuthenticated: Boolean(currentUser),
    isTeacher,
    isStudent,
    loading,
    isLoading: loading,
    authError,
    isFirebaseConfigured,
    login,
    register,
    forgotPassword,
    logout,
    refreshProfile,
    fetchStudents,
    clearError,
  };

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
};

export default AuthContext;
