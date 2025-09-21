"use client";
import { useState, useRef, useEffect, useCallback } from "react";
import Message from "@/components/Message";
import Sound from "@/components/Sound";
import { getBackendUrl } from "@/utils/config";
import { apiSessionsList } from "@/lib/api";
import { useTaskManagement } from "@/hooks/useTaskManagement";
import { useChat } from "@/hooks/useChat";

import HUD from "@/components/HUD";
import TasksPanel from "@/components/TasksPanel";
import ChatSidebar from "@/components/ChatSidebar";

import Image from "next/image";
import { ArrowRight, Paperclip, Mic } from "lucide-react";
import FileIcon from "@/components/FileIcon";
import { ChatMessage, ChatSession, RawSession } from "@/types/chat";

function createOptimisticSession(sessionId: string, title = "New Chat"): ChatSession {
  return {
    id: sessionId,
    title,
    last_message: "",
    created_at: new Date().toISOString(),
    message_count: 0,
    is_active: true,
    status: "active",
    version: 1
  };
}

const MAX_INPUT_HEIGHT = 320;
const FALLBACK_INPUT_HEIGHT = 40;
const MEMORY_PREF_KEY = 'eclipse_memory_enabled';



export default function Home() {
  const sessionCacheKey = (sid: string) => `eclipse_session_history_${sid}`;

  // Use the chat hook for all chat-related state and logic
  const taskManagement = useTaskManagement();
  const {
    taskCandByIndex,
    handleTaskAdd,
    handleTaskDismiss,
    extractTaskCandidates,
    pendingSuggestions,
    fetchTaskSuggestions,
    approveTaskSuggestion,
    rejectTaskSuggestion
  } = taskManagement;

  const {
    messages,
    setMessages,
    input,
    setInput,
    loading,
    pendingFiles,
    setPendingFiles,
    sendMessage: sendChatMessage
  } = useChat({
    taskManagement,
    onTaskSuggestionsUpdate: fetchTaskSuggestions
  });

  const sendMessageRef = useRef<((message: string) => Promise<void>) | null>(null);

  const handleKeyDown = useCallback((e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      e.stopPropagation(); // Prevent form submission
      sendMessageRef.current?.(input);
    }
  }, [input]);
  
  // Refs
  const listRef = useRef<HTMLDivElement | null>(null);
  const inputRef = useRef<HTMLTextAreaElement | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const recordedChunksRef = useRef<Blob[]>([]);
  const scrollAnimRef = useRef<number | null>(null);
  const transcribeIntervalRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const baseInputHeightRef = useRef<number>(0);

  const adjustTextareaHeight = useCallback(() => {
    const el = inputRef.current;
    if (!el) return;

    if (!baseInputHeightRef.current) {
      let initialHeight = el.offsetHeight;
      if (!initialHeight || initialHeight <= 0) {
        initialHeight = el.scrollHeight;
      }
      if ((!initialHeight || initialHeight <= 0) && typeof window !== 'undefined') {
        try {
          const computed = window.getComputedStyle(el);
          const padding = parseFloat(computed.paddingTop || '0') + parseFloat(computed.paddingBottom || '0');
          const lineHeight = parseFloat(computed.lineHeight || '0');
          initialHeight = lineHeight + padding;
        } catch {
          initialHeight = FALLBACK_INPUT_HEIGHT;
        }
      }
      baseInputHeightRef.current = Math.max(initialHeight || FALLBACK_INPUT_HEIGHT, FALLBACK_INPUT_HEIGHT);
    }

    const minHeight = baseInputHeightRef.current || FALLBACK_INPUT_HEIGHT;

    el.style.height = 'auto';

    const value = el.value;
    if (!value.trim()) {
      el.style.height = `${minHeight}px`;
      return;
    }

    const nextHeight = Math.min(Math.max(el.scrollHeight, minHeight), MAX_INPUT_HEIGHT);
    el.style.height = `${nextHeight}px`;
  }, []);

  const handleInputChange = useCallback((e: React.ChangeEvent<HTMLTextAreaElement>) => {
    setInput(e.target.value);
    adjustTextareaHeight();
  }, [setInput, adjustTextareaHeight]);

  const isLikelyCodeSnippet = useCallback((rawText: string) => {
    const text = rawText.trim();
    if (!text) return false;
    if (text.includes('```')) return true;

    const lines = text.split(/\r?\n/).filter(line => line.trim().length > 0);
    if (lines.length < 2) return false;

    const keywordPattern = /\b(function|class|import|export|const|let|var|if|for|while|return|=>)\b/;
    const structuralPattern = /[{}();<>]/;
    const indentationPattern = /^( {2,}|\t)/;

    let keywordMatches = 0;
    let structuralMatches = 0;

    for (const line of lines) {
      if (keywordPattern.test(line)) keywordMatches += 1;
      if (structuralPattern.test(line) || indentationPattern.test(line)) structuralMatches += 1;
    }

    return keywordMatches >= 2 || (keywordMatches >= 1 && structuralMatches >= 1);
  }, []);

  // State
  const [recording, setRecording] = useState(false);
  const [transcribing, setTranscribing] = useState(false);

  const [activeSession, setActiveSession] = useState<string>('');
  const [showTasks, setShowTasks] = useState(false);
  const [chatSidebarOpen, setChatSidebarOpen] = useState(false);
  const [prefetchedSessions, setPrefetchedSessions] = useState<ChatSession[]>([]);
  const [sessionsLoaded, setSessionsLoaded] = useState(false);
  const [isClient, setIsClient] = useState(false);
  const [creatingSession, setCreatingSession] = useState(false);
  const [memoryEnabled, setMemoryEnabled] = useState(true);


  const [healthy, setHealthy] = useState<boolean | null>(null);
  const [refreshSidebar, setRefreshSidebar] = useState(0);
  const isSwitchingRef = useRef(false);
  const bootstrapCreatingRef = useRef(false);

  const setActiveSessionId = useCallback((sessionIdValue: string) => {
    setActiveSession(sessionIdValue);
    if (typeof window !== 'undefined') {
      try {
        if (sessionIdValue) {
          localStorage.setItem('eclipse_session_id', sessionIdValue);
        } else {
          localStorage.removeItem('eclipse_session_id');
        }
      } catch {}
    }
  }, []);

  const pendingSessionPromiseRef = useRef<Promise<string> | null>(null);

  const registerSession = useCallback(async (title: string) => {
    const response = await fetch(`${getBackendUrl()}/api/sessions`, {
      method: "POST",
      headers: {
        'Content-Type': 'application/json',
        'X-API-Key': process.env.NEXT_PUBLIC_BACKEND_TOKEN || ''
      },
      body: JSON.stringify({
        user_id: "soumya",
        title
      })
    });

    if (!response.ok) {
      throw new Error(`Failed to register session: ${response.status}`);
    }

    const data = await response.json();
    const newId = data?.session?.id ? String(data.session.id) : '';
    if (!newId) {
      throw new Error('Backend did not return a session id');
    }

    return newId;
  }, []);

  const handleSessionRegistered = useCallback((sessionIdValue: string, sessionTitle = "New Chat") => {
    setPrefetchedSessions(prev => {
      if (prev.some(session => session.id === sessionIdValue)) {
        return prev;
      }

      const optimisticSession = createOptimisticSession(sessionIdValue, sessionTitle);
      const nextSessions = [optimisticSession, ...prev];

      if (typeof window !== 'undefined') {
        try {
          localStorage.setItem("eclipse_chat_sessions_cache", JSON.stringify({
            sessions: nextSessions,
            timestamp: Date.now()
          }));
        } catch {}
      }

      return nextSessions;
    });

    setActiveSessionId(sessionIdValue);
    setRefreshSidebar(prev => prev + 1);
  }, [setActiveSessionId, setPrefetchedSessions]);

  const ensureActiveSession = useCallback(
    async (options?: { forceNew?: boolean; title?: string }) => {
      const forceNew = options?.forceNew ?? false;

      if (!forceNew) {
        if (activeSession) {
          return activeSession;
        }

        if (typeof window !== 'undefined') {
          try {
            const stored = localStorage.getItem('eclipse_session_id');
            if (stored) {
              setActiveSessionId(stored);
              return stored;
            }
          } catch {}
        }

        return '';
      }

      if (pendingSessionPromiseRef.current) {
        return pendingSessionPromiseRef.current;
      }

      bootstrapCreatingRef.current = true;
      const creationPromise = (async () => {
        try {
          const title = options?.title ?? `New Chat ${new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}`;
          const newId = await registerSession(title);
          handleSessionRegistered(newId, title);
          setMessages([]);
          setPendingFiles([]);
          return newId;
        } catch (error) {
          console.error("Error ensuring active session:", error);
          throw error;
        } finally {
          bootstrapCreatingRef.current = false;
          pendingSessionPromiseRef.current = null;
        }
      })();

      pendingSessionPromiseRef.current = creationPromise;

      try {
        const newSessionId = await creationPromise;
        return newSessionId;
      } catch {
        return '';
      }
    },
    [activeSession, registerSession, handleSessionRegistered, setActiveSessionId, setMessages, setPendingFiles]
  );

  // (Removed unused local updateSessionTitle helper — apiSessionUpdateTitle covers this.)

  // Initialize component on mount
  useEffect(() => {
    setIsClient(true);
  }, []);

  useEffect(() => {
    if (!isClient) return;
    try {
      const stored = localStorage.getItem(MEMORY_PREF_KEY);
      if (stored !== null) {
        setMemoryEnabled(stored === 'true');
      }
    } catch {}
  }, [isClient]);

  useEffect(() => {
    if (!isClient) return;
    try {
      localStorage.setItem(MEMORY_PREF_KEY, memoryEnabled ? 'true' : 'false');
    } catch {}
  }, [memoryEnabled, isClient]);

  useEffect(() => {
    adjustTextareaHeight();
  }, [adjustTextareaHeight]);

  useEffect(() => {
    adjustTextareaHeight();
  }, [input, adjustTextareaHeight]);

  useEffect(() => {
    fetchTaskSuggestions();
  }, [fetchTaskSuggestions]);

  useEffect(() => {
    if (showTasks) {
      fetchTaskSuggestions();
    }
  }, [showTasks, fetchTaskSuggestions]);

  useEffect(() => {
    if (!isClient || !activeSession) return;

    // When actively switching via sidebar we rely on handleSessionSelect instead.
    if (isSwitchingRef.current) {
      inputRef.current?.focus();
      return;
    }

    let cancelled = false;
    let hasCachedMessages = false;

    try {
      const cached = localStorage.getItem(sessionCacheKey(activeSession));
      if (cached) {
        const parsed = JSON.parse(cached) as ChatMessage[];
        if (Array.isArray(parsed) && parsed.length) {
          hasCachedMessages = true;
          setMessages(parsed);
        }
      }
    } catch {
      // Ignore cache parsing issues; fall back to refetch.
    }

    if (!hasCachedMessages) {
      (async () => {
        try {
          const response = await fetch(`/api/sessions/${activeSession}/history?user_id=soumya`);
          if (!response.ok) return;
          const data = await response.json();
          if (cancelled) return;
          const historyMessages: ChatMessage[] = (data.messages || []).map((msg: { role: string; content: string; sources?: { path: string; score: number }[] }) => ({
            role: msg.role,
            content: msg.content,
            sources: msg.sources || [],
            formatted: true
          }));
          setMessages(historyMessages);
          try {
            localStorage.setItem(sessionCacheKey(activeSession), JSON.stringify(historyMessages));
          } catch {}
        } catch (error) {
          console.error("Error hydrating session history:", error);
        }
      })();
    }

    inputRef.current?.focus();

    return () => {
      cancelled = true;
    };
  }, [isClient, activeSession, setMessages]);

  const createNewChatSession = useCallback(async () => {
    try {
      setCreatingSession(true);
      setMessages([]);
      setPendingFiles([]);

      const newId = await ensureActiveSession({ forceNew: true });
      inputRef.current?.focus();
      return newId || undefined;
    } catch (error) {
      console.error("Error creating new session:", error);
      return undefined;
    } finally {
      setCreatingSession(false);
    }
  }, [ensureActiveSession, setMessages, setPendingFiles]);

  const handleSessionSelect = async (sessionId?: string | null, prefetchedMessages?: ChatMessage[]) => {
    isSwitchingRef.current = true;
    // Reset file attachments only
    setPendingFiles([]);

    if (!sessionId) {
      setActiveSessionId('');
      setMessages([]);
      isSwitchingRef.current = false;
      return;
    }

    setActiveSessionId(sessionId);

    // 1) Prefer prefetched messages (instant)
    if (prefetchedMessages && prefetchedMessages.length > 0) {
      setMessages(prefetchedMessages);
    } else {
      // 2) Try local cache per session for instant load
      try {
        const cached = localStorage.getItem(sessionCacheKey(sessionId));
        if (cached) {
          const parsed = JSON.parse(cached) as ChatMessage[];
          if (Array.isArray(parsed) && parsed.length) {
            setMessages(parsed);
          } else {
            // If no cache, clear to avoid mixing contexts
            setMessages([]);
          }
        } else {
          setMessages([]);
        }
      } catch {
        setMessages([]);
      }
    }

    // 3) Fetch fresh from API in background and update cache
    try {
      const response = await fetch(`/api/sessions/${sessionId}/history?user_id=soumya`);
      if (response.ok) {
        const data = await response.json();
        const historyMessages: ChatMessage[] = (data.messages || []).map((msg: { role: string; content: string; sources?: { path: string; score: number }[] }) => ({
          role: msg.role,
          content: msg.content,
          sources: msg.sources || [],
          formatted: true
        }));
        setMessages(historyMessages);
        try { localStorage.setItem(sessionCacheKey(sessionId), JSON.stringify(historyMessages)); } catch {}
      }
    } catch (error) {
      console.error("Error loading session history:", error);
    } finally {
      // Allow saving again once session switch flow completes
      isSwitchingRef.current = false;
    }
  };

   useEffect(() => {
     const el = listRef.current;
     if (!el) return;
     // Only auto-scroll if user is already near the bottom
     const nearBottom = el.scrollHeight - el.scrollTop - el.clientHeight < 120;
     if (nearBottom) {
       el.scrollTo({ top: el.scrollHeight, behavior: "smooth" });
     }
   }, [messages]);

  // Load data and initialize on mount
  useEffect(() => {
    if (!isClient) return;

    setSessionsLoaded(false);

    // Load sessions
    (async () => {
      try {
        const data = await apiSessionsList("soumya");
        const rawSessions: RawSession[] = data.sessions || [];
        const sessions: ChatSession[] = rawSessions.map((s) => ({
          id: String(s.id),
          title: (s.title ?? 'New Chat') as string,
          last_message: (s.last_message ?? '') as string,
          created_at: (s.created_at ?? new Date().toISOString()) as string,
          message_count: typeof s.message_count === 'number' ? s.message_count : Number(s.message_count ?? 0),
          is_active: Boolean(s.is_active ?? true),
          status: (s.status ?? 'active') as string,
          version: typeof s.version === 'number' ? s.version : Number(s.version ?? 1)
        }));

        let sessionsToPersist: ChatSession[] = sessions;
        setPrefetchedSessions(prev => {
          let nextSessions = sessions;

          if (activeSession && !sessions.some(session => session.id === activeSession)) {
            const existingActive = prev.find(session => session.id === activeSession);
            const optimistic = existingActive ?? createOptimisticSession(activeSession);
            nextSessions = [optimistic, ...sessions];
          }

          sessionsToPersist = nextSessions;
          return nextSessions;
        });

        if (typeof window !== 'undefined') {
          try {
            localStorage.setItem("eclipse_chat_sessions_cache", JSON.stringify({
              sessions: sessionsToPersist,
              timestamp: Date.now()
            }));
          } catch {}
        }
      } catch {}
      finally {
        setSessionsLoaded(true);
      }
    })();

    // Focus input
    inputRef.current?.focus();
  }, [isClient, setMessages, refreshSidebar, activeSession]);

  useEffect(() => {
    if (!isClient || !sessionsLoaded) return;

    if (prefetchedSessions.length === 0) {
      if (activeSession) {
        setActiveSessionId('');
      }
      setMessages([]);
      return;
    }

    const availableIds = new Set(prefetchedSessions.map(session => session.id));

    let storedId: string | null = null;
    if (typeof window !== 'undefined') {
      try {
        storedId = localStorage.getItem('eclipse_session_id');
      } catch {}
    }

    const creationPending = bootstrapCreatingRef.current || !!pendingSessionPromiseRef.current;

    if (storedId && availableIds.has(storedId)) {
      if (activeSession !== storedId) {
        setActiveSessionId(storedId);
      }
      return;
    }

    if (activeSession) {
      if (availableIds.has(activeSession)) {
        return;
      }

      if (creationPending && storedId === activeSession) {
        return;
      }

      // Keep the current active session even if it hasn't arrived in the latest payload yet.
      return;
    }

    const fallback = prefetchedSessions[0]?.id;
    if (fallback) {
      setActiveSessionId(fallback);
    }
  }, [prefetchedSessions, isClient, sessionsLoaded, activeSession, setActiveSessionId, setMessages]);

  // Persist messages on change (per-session cache only)
  useEffect(() => {
    if (!isClient) return;
    if (isSwitchingRef.current) return; // avoid saving under wrong session during switch
    try {
      if (activeSession) {
        localStorage.setItem(sessionCacheKey(activeSession), JSON.stringify(messages));
      }
    } catch {}
  }, [messages, isClient, activeSession]);
  
  // Check health on mount
  useEffect(() => {
    // Initial health check
    checkHealth();
    
    // Set up periodic health checks every 30 seconds
    const healthInterval = setInterval(checkHealth, 30000);
    
    return () => clearInterval(healthInterval);
  }, []);
  
  // Health check function
  const checkHealth = async () => {
    try {
      const response = await fetch(`${getBackendUrl()}/health`, { cache: "no-store" });
      const data = await response.json();
      setHealthy(data.status === "ok");
    } catch (error) {
      setHealthy(false);
      console.error("Health check failed:", error);
    }
  };

  // Listen for sidebar refresh events
  useEffect(() => {
    const handleRefreshSidebar = () => {
      setRefreshSidebar(prev => prev + 1);
    };

    window.addEventListener('refreshSidebar', handleRefreshSidebar);
    return () => window.removeEventListener('refreshSidebar', handleRefreshSidebar);
  }, []);

  const startRecording = useCallback(async () => {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      recordedChunksRef.current = [];
      const mr = new MediaRecorder(stream);
      mediaRecorderRef.current = mr;
      mr.ondataavailable = (evt) => {
        if (evt.data && evt.data.size > 0) recordedChunksRef.current.push(evt.data);
      };
      mr.onstop = async () => {
        setTranscribing(true);
        try {
          if (transcribeIntervalRef.current) {
            clearInterval(transcribeIntervalRef.current);
          }
        } catch {}
        // Transcribing dots animation removed to reduce clutter
        try {
          const blob = new Blob(recordedChunksRef.current, { type: mr.mimeType || 'audio/webm' });
          const form = new FormData();
          form.append('audio', blob, 'audio.webm');
          const resp = await fetch('/api/transcribe', { method: 'POST', body: form });
          const data = await resp.json();
          if (!resp.ok) throw new Error((data as { error?: string })?.error || 'Transcription failed');
          const txt = (data as { text?: string })?.text || '';
          setInput((prev) => (prev ? prev + ' ' + txt : txt));
          inputRef.current?.focus();
        } catch (err: unknown) {
          const errorMessage = err instanceof Error ? err.message : 'Unknown error occurred';
          console.error(errorMessage);
        } finally {
          // release tracks
          stream.getTracks().forEach(t => t.stop());
          setTranscribing(false);
          try {
            if (transcribeIntervalRef.current) {
              clearInterval(transcribeIntervalRef.current);
            }
          } catch {}
        }
      };
      mr.start();
      setRecording(true);
    } catch (err) {
      console.error(err);
      setRecording(false);
    }
  }, [setInput, setTranscribing, setRecording]);

  const stopRecording = useCallback(() => {
    try {
      mediaRecorderRef.current?.stop();
    } catch {}
    setRecording(false);
  }, [setRecording]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const mod = e.metaKey || e.ctrlKey;
      if (mod && e.key.toLowerCase() === 'k') {
        if (e.repeat) return;
        e.preventDefault();
        createNewChatSession();
      }
      if (mod && e.key.toLowerCase() === 'j') {
        e.preventDefault();
        setShowTasks(!showTasks);
      }
      // Mic hotkeys: Cmd+M, F2, or F5 toggle recording
      if ((mod && e.key.toLowerCase() === 'm') || e.key === 'F2' || e.key === 'F5') {
        e.preventDefault();
        if (recording) {
          stopRecording();
        } else {
          startRecording();
        }
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [recording, showTasks, createNewChatSession, startRecording, stopRecording]);

  // Edge swipe to open sidebar on mobile
  useEffect(() => {
    let startX = 0;
    let startY = 0;
    let tracking = false;
    const onTouchStart = (e: TouchEvent) => {
      if (window.innerWidth >= 640) return; // mobile only
      const t = e.touches[0];
      if (t.clientX < 20) {
        startX = t.clientX;
        startY = t.clientY;
        tracking = true;
      }
    };
    const onTouchMove = (e: TouchEvent) => {
      if (!tracking) return;
      const t = e.touches[0];
      const dx = t.clientX - startX;
      const dy = Math.abs(t.clientY - startY);
      if (dx > 40 && dy < 60) {
        setChatSidebarOpen(true);
        tracking = false;
      }
    };
    const onTouchEnd = () => { tracking = false; };
    window.addEventListener('touchstart', onTouchStart, { passive: true });
    window.addEventListener('touchmove', onTouchMove, { passive: true });
    window.addEventListener('touchend', onTouchEnd, { passive: true });
    return () => {
      window.removeEventListener('touchstart', onTouchStart);
      window.removeEventListener('touchmove', onTouchMove);
      window.removeEventListener('touchend', onTouchEnd);
    };
  }, []);

  const [isSendingMessage, setIsSendingMessage] = useState(false);

  const sendMessage = async (userMessage: string) => {
    if (!userMessage.trim()) return;

    // Prevent multiple simultaneous calls
    if (isSendingMessage) {
      return;
    }

    setIsSendingMessage(true);

    try {
      let targetSession = activeSession;

      if (pendingSessionPromiseRef.current) {
        try {
          targetSession = await pendingSessionPromiseRef.current;
        } catch {
          targetSession = '';
        }
      }

      if (!targetSession) {
        console.warn("No active session. Create a new chat first.");
        return;
      }

      // Call the hook's sendMessage function (handles task extraction and session title updates)
      await sendChatMessage(
        userMessage,
        targetSession,
        extractTaskCandidates,
        smoothScrollToBottom,
        listRef as React.RefObject<HTMLDivElement>,
        {
          useMemory: memoryEnabled,
          useRag: memoryEnabled
        }
      );

      // Trigger sidebar refresh after message is sent (for session title updates)
      if (messages.length === 0) {
          console.log("DEBUG: Triggering sidebar refresh for first message");
          setRefreshSidebar(prev => prev + 1);
      }
    } finally {
      setIsSendingMessage(false);
    }
  };

  // Update the ref after sendMessage is defined
  sendMessageRef.current = sendMessage;


  // Smooth scroll helper for message list
  function smoothScrollToBottom(duration = 500) {
    const el = listRef.current as HTMLDivElement | null;
    if (!el) return;
    if (scrollAnimRef.current) cancelAnimationFrame(scrollAnimRef.current);
    const start = el.scrollTop;
    const end = el.scrollHeight - el.clientHeight;
    const change = end - start;
    const startTime = performance.now();
    const ease = (t: number) => (t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2);
    const step = (now: number) => {
      const elapsed = Math.min((now - startTime) / duration, 1);
      el.scrollTop = start + change * ease(elapsed);
      if (elapsed < 1) {
        scrollAnimRef.current = requestAnimationFrame(step);
      } else {
        scrollAnimRef.current = null;
      }
    };
    scrollAnimRef.current = requestAnimationFrame(step);
  }





  // Paste functionality for text and code
  useEffect(() => {
    const el = document;
    const onPaste = async (e: ClipboardEvent) => {
      if (!e.clipboardData) return;
      const items = e.clipboardData.items;
      if (!items || items.length === 0) return;

      for (let i = 0; i < items.length; i++) {
        const item = items[i];
        if (item.type.startsWith("text/")) {
          item.getAsString((text) => {
            if (!text) return;
            if (isLikelyCodeSnippet(text)) {
              const blob = new Blob([text], { type: 'text/markdown' });
              const file = new File([blob], 'pasted-code.md', { type: 'text/markdown' });
              setPendingFiles(prev => [...prev, file]);
            } else {
              setInput(prev => {
                if (!prev) {
                  return text;
                }
                const needsSeparator = !prev.endsWith(' ') && !prev.endsWith('\n') && !text.startsWith('\n');
                return needsSeparator ? `${prev} ${text}` : `${prev}${text}`;
              });
              if (typeof window !== 'undefined') {
                window.requestAnimationFrame(adjustTextareaHeight);
              }
            }
          });
        } else if (item.type.startsWith("application/") || item.type.startsWith("image/")) {
          const file = item.getAsFile();
          if (file) setPendingFiles(prev => [...prev, file]);
        }
      }
    };
    el.addEventListener('paste', onPaste as unknown as EventListener);
    return () => {
      el.removeEventListener('paste', onPaste as unknown as EventListener);
    };
  }, [setInput, setPendingFiles, isLikelyCodeSnippet, adjustTextareaHeight]);

  return (
    <div className="min-h-screen bg-black text-white">
      {/* Main Content */}
      <div className="transition-all duration-300">
        {/* Header */}
                <header className="sticky top-0 z-30 bg-black/90 backdrop-blur-xl border-b border-white/10 shadow-lg">
          <div className="max-w-7xl mx-auto px-3 sm:px-4 lg:px-6 py-2 sm:py-4">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-3 sm:gap-4">
                <button
                  onClick={() => setChatSidebarOpen(!chatSidebarOpen)}
                  className="inline-flex items-center justify-center p-1 opacity-80 hover:opacity-100 transition-opacity"
                  aria-label="Toggle chat sidebar"
                  title="Chats"
                >
                  <Image
                    src="/icons/sidebar.png"
                    alt="Sidebar"
                    width={32}
                    height={32}
                    className="w-8 h-8 sm:w-8 sm:h-8 object-contain invert"
                    priority
                  />
                </button>
                <div className="hidden sm:flex items-center gap-2">
                  <h1 className="text-lg sm:text-xl font-bold text-white">Eclipse</h1>
                  <span className="text-xs text-white/40 bg-white/10 px-2 py-1 rounded-lg">Assistant</span>
                </div>
                <div className="sm:hidden">
                  <h1 className="text-lg font-bold text-white">Eclipse</h1>
                </div>
              </div>
              
              <div className="flex items-center gap-2 sm:gap-4">
                {/* Tasks button always visible, Memories/Reindex only on desktop */}
                <button
                  onClick={() => setShowTasks(!showTasks)}
                  className="relative text-xs text-white/60 hover:text-white transition-colors hover:bg-white/10 px-3 py-2 rounded-lg border border-white/20 ml-6"
                >
                  <span>Tasks</span>
                  {pendingSuggestions.length > 0 && (
                    <span className="absolute -right-1 -top-1 flex h-3 w-3">
                      <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-amber-400 opacity-75"></span>
                      <span className="relative inline-flex rounded-full h-3 w-3 bg-amber-400"></span>
                    </span>
                  )}
                </button>
                {/* Mobile: New Chat quick action */}
                <button
                  onClick={createNewChatSession}
                  disabled={creatingSession}
                  className="sm:hidden inline-flex items-center justify-center p-1 opacity-80 hover:opacity-100 transition-opacity disabled:opacity-60 disabled:cursor-not-allowed"
                  aria-label="New chat"
                  title="New chat"
                >
                  <Image
                    src="/icons/newchat.png"
                    alt="New Chat"
                    width={28}
                    height={28}
                    className="w-7 h-7 object-contain invert"
                    priority
                  />
                </button>
                {/* Desktop only: Memories and Reindex */}
                <div className="hidden sm:flex items-center gap-2">
                  <button
                    onClick={() => window.location.href = '/memories'}
                    className="text-xs text-white/60 hover:text-white transition-colors hover:bg-white/10 px-3 py-2 rounded-lg border border-white/20"
                  >
                    <span>Memories</span>
                  </button>
                  <button
                      onClick={async () => {
                        try {
                          const r = await fetch(`${getBackendUrl()}/admin/reindex`, {
                            method: "POST",
                            headers: {
                              'X-API-Key': process.env.NEXT_PUBLIC_BACKEND_TOKEN || ''
                            }
                          });
                          const d = await r.json();
                          if (!r.ok || !d?.ok) throw new Error(d?.error || "Reindex failed");
                          alert("Reindex started / completed.");
                        } catch (e: unknown) {
                          const errorMessage = e instanceof Error ? e.message : 'Unknown error occurred';
                          alert(`Reindex error: ${errorMessage}`);
                        }
                      }}
                      className="text-xs text-white/60 hover:text-white transition-colors hover:bg-white/10 px-3 py-2 rounded-lg border border-white/20"
                    >
                      <span>Reindex</span>
                    </button>
                </div>
                  <div className="hidden sm:flex items-center gap-2">
                    <div className="flex items-center gap-2">
                      <div className={`w-2 h-2 rounded-full transition-colors duration-300 ${
                        healthy === null ? "bg-gray-500" : 
                        healthy ? "bg-green-500" : "bg-red-500"
                      }`} />
                    </div>
                  </div>
                <div className="sm:hidden">
                  <div className="flex items-center gap-2">
                    {/* <div className="text-xs text-white/40">
                      Backend
                    </div> */}
                    <div className={`w-2 h-2 rounded-full transition-colors duration-300 ${
                      healthy === null ? "bg-gray-500" : 
                      healthy ? "bg-green-500" : "bg-red-500"
                    }`} />
                  </div>
                </div>
              </div>
            </div>
          </div>
        </header>

        <main className="flex-1">
          <div ref={listRef} className="scrollbar-thin max-w-5xl mx-auto px-2 sm:px-3 lg:px-6 py-3 sm:py-5 space-y-3 sm:space-y-3.5 overflow-y-auto" style={{ height: "calc(100dvh - 140px)", scrollbarGutter: "stable both-edges" }}>
            {messages.map((m, i) => {
              // Use a stable key based on role, content hash, and index
              const contentHash = m.content.substring(0, 20).replace(/\s+/g, '-').toLowerCase();
              const stableKey = `${m.role}-${contentHash}-${i}`;

              return (
                <Message
                  key={stableKey}
                  role={m.role}
                  content={m.content}
                  sources={m.sources}
                  attachments={m.attachments}
                    taskCandidates={m.role === 'user' ? (taskCandByIndex[i] || []) : []}
                    onTaskAdd={async (title: string) => {
                      const result = await handleTaskAdd(title)();
                      if (result && result.success) {
                        // Add task creation info to chat context for LLM awareness
                        const taskMessage = {
                          role: 'system' as const,
                          content: `Task "${title}" has been ${result.isAutoAdded ? 'automatically ' : ''}added to your task list.`,
                          sources: [],
                          formatted: true
                        };
                        setMessages(prev => [...prev, taskMessage]);
                      }
                    }}
                    onTaskDismiss={handleTaskDismiss(i)}
                  />
                );
              })}
            {/* Spacer to ensure last message stays above the fixed input */}
            <div className="h-5 sm:h-5" />
            {/* Removed in-message typing loader for minimal design */}
          </div>
        </main>

        {/* Floating input bar */}
        <div className="fixed bottom-4 sm:bottom-6 inset-x-0 px-2 sm:px-3 pointer-events-none">
          <div className="max-w-5xl mx-auto pointer-events-auto">
            {/* File uploads display - above the input bar */}
            {pendingFiles.length > 0 && (
              <div className="mb-3 flex flex-wrap gap-2 justify-center">
                {pendingFiles.map((f, i) => (
                  <div key={i} className="inline-flex items-center gap-2 text-xs sm:text-sm bg-white/10 border border-white/20 rounded-lg px-3 py-2 backdrop-blur-sm max-w-full">
                    <FileIcon file={f} />
                    <span className="text-white/90 font-medium max-w-[120px] sm:max-w-[150px] lg:max-w-none truncate">{f.name}</span>
                    <button
                      type="button"
                      aria-label={`Remove ${f.name}`}
                      onClick={() => setPendingFiles(prev => prev.filter((_, idx) => idx !== i))}
                      className="opacity-60 hover:opacity-100 ml-2 text-gray-400 hover:text-white transition-opacity flex-shrink-0 w-5 h-5 flex items-center justify-center"
                    >
                      ×
                    </button>
                  </div>
                ))}
              </div>
            )}
            
            {/* Main input bar - Responsive layout */}
            <form
              onSubmit={(e) => {
                e.preventDefault();
                if (input.trim() && !loading) {
                  sendMessageRef.current?.(input);
                }
              }}
              className="relative rounded-2xl border border-white/20 bg-black/80 backdrop-blur-xl shadow-2xl transition-all duration-200 overflow-hidden pt-0"
            >
              {loading && <div className="loading-underline" />}

              {/* Mobile: Two-row layout, Desktop: Single row */}
              <div className="md:hidden">
                {/* Mobile Upper Row - Text Input */}
                <div className="px-2 py-1">
                  <div className="relative">
                    <textarea
                      id="chat-input"
                      name="chat-input"
                      value={input}
                      onChange={handleInputChange}
                      onKeyDown={handleKeyDown}
                      placeholder={loading ? "Waiting for reply..." : creatingSession ? "Creating new chat..." : "Hey soumya"}
                      ref={inputRef}
                      rows={1}
                      className="w-full bg-transparent text-white px-0 pt-0.5 outline-none placeholder:text-white/40 resize-none overflow-y-auto text-sm sm:text-base"
                      style={{
                        border: 'none',
                        boxShadow: 'none',
                        minHeight: '0px'
                      }}
                    />
                  </div>
                </div>

                {/* Mobile Lower Row - Action Buttons */}
                <div className="flex items-center justify-between px-2 py-0.5">
                  <div className="flex items-center gap-1">
                    <button
                      type="button"
                      aria-label="Upload files"
                      title="Upload files"
                      disabled={loading}
                      onClick={() => fileInputRef.current?.click()}
                      className="inline-flex items-center justify-center w-7 h-7 text-white/60 hover:text-white hover:bg-white/10 transition-colors flex-shrink-0 rounded-lg"
                    >
                      <Paperclip size={20} className="sm:w-[20px] sm:h-[20px]" />
                    </button>
                    <button
                      type="button"
                      onClick={() => setMemoryEnabled((prev) => !prev)}
                      className="inline-flex items-center justify-center h-7"
                      aria-pressed={memoryEnabled}
                      aria-label="Toggle memory context"
                      title="Toggle memory context"
                    >
                      <span
                        className={`relative inline-flex items-center h-4 w-8 rounded-full border border-white/25 transition-colors duration-200 ${memoryEnabled ? 'bg-emerald-500/80' : 'bg-rose-500/80'}`}
                      >
                        <span
                          className={`absolute h-3.5 w-3.5 rounded-full bg-white shadow transition-transform duration-200 ${memoryEnabled ? 'translate-x-4' : 'translate-x-0.5'}`}
                        />
                      </span>
                    </button>
                  </div>

                  {/* Right side - Mic and Send buttons */}
                  <div className="flex items-center gap-1">
                    {/* Microphone button */}
                    <button
                      type="button"
                      aria-label={recording ? "Stop recording" : transcribing ? "Transcribing..." : "Start recording"}
                      title={recording ? "Stop recording" : transcribing ? "Transcribing..." : "Start recording (F5 / F2 / Cmd+M)"}
                      onClick={() => {
                        if (recording) {
                          stopRecording();
                        } else if (!transcribing) {
                          startRecording();
                        }
                      }}
                      className={"inline-flex items-center justify-center w-7 h-7 rounded-xl border transition-all duration-200 flex-shrink-0 relative " + (recording ? "bg-red-500/20 text-red-400 border-red-500/30" : transcribing ? "bg-blue-500/20 text-blue-400 border-blue-500/30" : "text-white/60 hover:text-white hover:bg-white/10 border-white/20")}
                    >
                      <div className="relative">
                        {/* Show mic icon only when not recording or transcribing */}
                        {!recording && !transcribing && (
                          <Mic size={20} className="sm:w-[20px] sm:h-[20px]" />
                        )}
                        {recording && (
                          // Wave animation for recording
                          <div className="flex items-center justify-center">
                            <div className="flex space-x-0.5">
                              <div className="w-0.5 h-2 bg-red-400 animate-pulse" style={{ animationDelay: '0ms', animationDuration: '1s' }}></div>
                              <div className="w-0.5 h-3 bg-red-400 animate-pulse" style={{ animationDelay: '200ms', animationDuration: '1s' }}></div>
                              <div className="w-0.5 h-2 bg-red-400 animate-pulse" style={{ animationDelay: '400ms', animationDuration: '1s' }}></div>
                            </div>
                          </div>
                        )}
                        {transcribing && (
                          // Loading spinner for transcribing
                          <div className="flex items-center justify-center">
                            <div className="w-3 h-3 border-2 border-blue-400 border-t-transparent rounded-full animate-spin"></div>
                          </div>
                        )}
                      </div>
                    </button>

                    {/* Send button */}
                    <button
                      type="submit"
                      disabled={loading || !activeSession || creatingSession || isSendingMessage}
                      aria-label="Send"
                      title="Send"
                      className="inline-flex items-center justify-center w-20 h-6 rounded-xl bg-white text-black/80 disabled:opacity-50 hover:bg-gray-100 border border-white/20 shadow-md flex-shrink-0 transition-all duration-200 px-2"
                    >
                      <span className="text-sm font-medium">Send</span>
                    </button>
                  </div>
                </div>
              </div>

              {/* Desktop: Single row layout */}
              <div className="hidden md:flex items-center gap-3 px-4 py-2">
                {/* Upload button */}
                <button
                  type="button"
                  aria-label="Upload files"
                  title="Upload files"
                  disabled={loading}
                  onClick={() => fileInputRef.current?.click()}
                  className="inline-flex items-center justify-center w-9 h-9 text-white/60 hover:text-white hover:bg-white/10 transition-colors flex-shrink-0 rounded-lg"
                >
                  <Paperclip size={18} className="sm:w-[18px] sm:h-[18px]" />
                </button>
                <button
                  type="button"
                  onClick={() => setMemoryEnabled((prev) => !prev)}
                  className="hidden sm:inline-flex items-center justify-center h-9"
                  aria-pressed={memoryEnabled}
                  aria-label="Toggle memory context"
                  title="Toggle memory context"
                >
                  <span
                    className={`relative inline-flex items-center h-5 w-10 rounded-full border border-white/25 transition-colors duration-200 ${memoryEnabled ? 'bg-emerald-500/80' : 'bg-rose-500/80'}`}
                  >
                    <span
                      className={`absolute h-4 w-4 rounded-full bg-white shadow transition-transform duration-200 ${memoryEnabled ? 'translate-x-5' : 'translate-x-0.5'}`}
                    />
                  </span>
                </button>

                {/* Text input area */}
                <div className="flex-1 min-w-0 relative">
                  <textarea
                    id="chat-input"
                    name="chat-input"
                    value={input}
                    onChange={handleInputChange}
                    onKeyDown={handleKeyDown}
                    placeholder={loading ? "Waiting for reply..." : creatingSession ? "Creating new chat..." : "Hey soumya"}
                    ref={inputRef}
                    rows={1}
                    className="w-full bg-transparent text-white px-2 py-1 outline-none placeholder:text-white/40 resize-none overflow-y-auto text-sm sm:text-base"
                    style={{
                      border: 'none',
                      boxShadow: 'none',
                      minHeight: '0px'
                    }}
                  />
                </div>

                {/* Microphone button */}
                <button
                  type="button"
                  aria-label={recording ? "Stop recording" : transcribing ? "Transcribing..." : "Start recording"}
                  title={recording ? "Stop recording" : transcribing ? "Transcribing..." : "Start recording (F5 / F2 / Cmd+M)"}
                  onClick={() => {
                    if (recording) {
                      stopRecording();
                    } else if (!transcribing) {
                      startRecording();
                    }
                  }}
                  className={"inline-flex items-center justify-center w-9 h-9 rounded-xl border transition-all duration-200 flex-shrink-0 relative " + (recording ? "bg-red-500/20 text-red-400 border-red-500/30" : transcribing ? "bg-blue-500/20 text-blue-400 border-blue-500/30" : "text-white/60 hover:text-white hover:bg-white/10 border-white/20")}
                >
                  <div className="relative">
                    {/* Show mic icon only when not recording or transcribing */}
                    {!recording && !transcribing && (
                      <Mic size={18} className="sm:w-[18px] sm:h-[18px]" />
                    )}
                    {recording && (
                      // Wave animation for recording
                      <div className="flex items-center justify-center">
                        <div className="flex space-x-0.5">
                          <div className="w-0.5 h-2 bg-red-400 animate-pulse" style={{ animationDelay: '0ms', animationDuration: '1s' }}></div>
                          <div className="w-0.5 h-3 bg-red-400 animate-pulse" style={{ animationDelay: '200ms', animationDuration: '1s' }}></div>
                          <div className="w-0.5 h-2 bg-red-400 animate-pulse" style={{ animationDelay: '400ms', animationDuration: '1s' }}></div>
                        </div>
                      </div>
                    )}
                    {transcribing && (
                      // Loading spinner for transcribing
                      <div className="flex items-center justify-center">
                        <div className="w-4 h-4 border-2 border-blue-400 border-t-transparent rounded-full animate-spin"></div>
                      </div>
                    )}
                  </div>
                </button>

                {/* Send button */}
                    <button
                      type="submit"
                      disabled={loading || !activeSession || creatingSession || isSendingMessage}
                  aria-label="Send"
                  title="Send"
                  className="inline-flex items-center justify-center w-10 h-8 rounded-full bg-white text-black/80 disabled:opacity-50 hover:bg-gray-100 border border-white/20 shadow-md flex-shrink-0 transition-all duration-200"
                >
                  <ArrowRight size={16} className="sm:w-[16px] sm:h-[16px]" />
                </button>
              </div>

              {/* Hidden file input */}
              <input
                type="file"
                accept=".pdf,.md,.markdown,text/markdown,text/plain,application/pdf"
                multiple
                ref={fileInputRef}
                id="file-upload"
                name="file-upload"
                onChange={(e) => {
                  const files = Array.from(e.target.files || []);
                  if (files.length) {
                    // Don't auto-upload, just add to pending files
                    setPendingFiles((prev) => [...prev, ...files]);
                  }
                  // reset so selecting same file again re-triggers change
                  if (fileInputRef.current) fileInputRef.current.value = "";
                }}
                className="hidden"
              />
            </form>
          </div>
        </div>
        <Sound play={messages[messages.length - 1]?.role === "assistant"} />
      </div>

             {/* Existing Components */}
       <HUD />
       <TasksPanel
        isOpen={showTasks}
        onClose={() => setShowTasks(false)}
        suggestions={pendingSuggestions}
        onSuggestionApprove={approveTaskSuggestion}
        onSuggestionReject={rejectTaskSuggestion}
      />

       <ChatSidebar 
        isOpen={chatSidebarOpen}
        onClose={() => setChatSidebarOpen(false)}
        onSessionSelect={handleSessionSelect}
        onCreateSession={createNewChatSession}
        currentSessionId={activeSession}
        refreshTrigger={refreshSidebar}
        initialSessions={prefetchedSessions}
      />

    </div>
  );
}
