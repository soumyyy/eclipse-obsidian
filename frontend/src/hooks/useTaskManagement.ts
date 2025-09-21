import { useState, useCallback } from "react";
import {
  apiTaskCreate,
  apiTaskSuggestionsList,
  apiTaskSuggestionApprove,
  apiTaskSuggestionReject
} from "@/lib/api";
import { TaskCandidate } from "@/types/chat";

export interface TaskSuggestionItem {
  id: number;
  content: string;
  priority: number;
  confidence: number;
  due_text?: string | null;
  due_ts?: string | null;
  reason?: string | null;
  source_message?: string | null;
  created_at?: string;
}

export function useTaskManagement() {
  const [taskCandByIndex, setTaskCandByIndex] = useState<Record<number, TaskCandidate[]>>({});
  const [pendingSuggestions, setPendingSuggestions] = useState<TaskSuggestionItem[]>([]);
  const [suggestionsLoading, setSuggestionsLoading] = useState(false);

  const handleTaskAdd = useCallback((title: string, isAutoAdded: boolean = false) => {
    return async () => {
      try {
        await apiTaskCreate(title);
        console.log(`${isAutoAdded ? 'Auto-' : ''}Task created:`, title);

        // Return task creation info for LLM awareness
        return {
          title,
          isAutoAdded,
          success: true
        };
      } catch (error) {
        console.error("Failed to create task:", error);
        return {
          title,
          isAutoAdded,
          success: false,
          error: error
        };
      }
    };
  }, []);

  const handleTaskDismiss = useCallback((messageIndex: number) => {
    return (candidateIndex: number) => {
      setTaskCandByIndex(prev => {
        const updated = { ...prev };
        if (updated[messageIndex]) {
          updated[messageIndex] = updated[messageIndex].filter((_, idx) => idx !== candidateIndex);
        }
        return updated;
      });
    };
  }, []);

  const extractTaskCandidates = useCallback(async () => {
    // Legacy manual extraction retained for compatibility; no-op by default
    return;
  }, []);

  const fetchTaskSuggestions = useCallback(async () => {
    setSuggestionsLoading(true);
    try {
      const data = await apiTaskSuggestionsList("soumya", "pending", 50);
      type RawSuggestion = {
        id: number | string;
        content: string;
        priority?: number | null;
        confidence?: number | null;
        due_text?: string | null;
        due_ts?: string | null;
        reason?: string | null;
        source_message?: string | null;
        created_at?: string | null;
      };

      const normalized = (data?.suggestions || []).map((item: RawSuggestion) => ({
        id: Number(item.id),
        content: item.content,
        priority: item.priority ?? 2,
        confidence: item.confidence ?? 0.5,
        due_text: item.due_text ?? null,
        due_ts: item.due_ts ?? null,
        reason: item.reason ?? null,
        source_message: item.source_message ?? null,
        created_at: item.created_at ?? null
      }));
      setPendingSuggestions(normalized);
    } catch (error) {
      console.error("Failed to fetch task suggestions:", error);
    } finally {
      setSuggestionsLoading(false);
    }
  }, []);

  const approveTaskSuggestion = useCallback(async (suggestionId: number) => {
    try {
      await apiTaskSuggestionApprove(suggestionId);
      await fetchTaskSuggestions();
    } catch (error) {
      console.error("Failed to approve task suggestion:", error);
      throw error;
    }
  }, [fetchTaskSuggestions]);

  const rejectTaskSuggestion = useCallback(async (suggestionId: number) => {
    try {
      await apiTaskSuggestionReject(suggestionId);
      await fetchTaskSuggestions();
    } catch (error) {
      console.error("Failed to reject task suggestion:", error);
      throw error;
    }
  }, [fetchTaskSuggestions]);

  return {
    taskCandByIndex,
    setTaskCandByIndex,
    handleTaskAdd,
    handleTaskDismiss,
    extractTaskCandidates,
    pendingSuggestions,
    suggestionsLoading,
    fetchTaskSuggestions,
    approveTaskSuggestion,
    rejectTaskSuggestion
  };
}
