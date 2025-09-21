"use client";

import { useState, useEffect, useCallback } from "react";
import { X, Plus, Check } from "lucide-react";
import { apiTasksList, apiTaskCreate, apiTaskComplete } from "@/lib/api";
import type { TaskSuggestionItem } from "@/hooks/useTaskManagement";

interface Task {
  id: number;
  content: string;
  due_ts?: number;
  status: string;
  created_ts: number;
}

interface TasksPanelProps {
  isOpen: boolean;
  onClose: () => void;
  suggestions: TaskSuggestionItem[];
  onSuggestionApprove: (id: number) => Promise<void> | void;
  onSuggestionReject: (id: number) => Promise<void> | void;
}

export default function TasksPanel({ isOpen, onClose, suggestions, onSuggestionApprove, onSuggestionReject }: TasksPanelProps) {
  const [tasks, setTasks] = useState<Task[]>([]);
  const [newTask, setNewTask] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [completedTasks, setCompletedTasks] = useState<Task[]>([]);
  const [isUpdatingSuggestion, setIsUpdatingSuggestion] = useState(false);

  const sortTasks = (arr: Task[]) => [...arr].sort((a, b) => (b.created_ts ?? 0) - (a.created_ts ?? 0));

  const loadTasks = useCallback(async () => {
    setIsLoading(true);
    try {
      const data = await apiTasksList("soumya");
      if (data.ok) setTasks(sortTasks(data.tasks || []));
    } catch (error) {
      console.error("Error loading tasks:", error);
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    if (isOpen) {
      loadTasks();
    }
  }, [isOpen, loadTasks]);

  const addTask = async () => {
    if (!newTask.trim()) return;
    try {
      await apiTaskCreate(newTask, "soumya");
      setNewTask("");
      loadTasks();
    } catch (error) {
      console.error("Error adding task:", error);
    }
  };

  const completeTask = async (taskId: number) => {
    try {
      await apiTaskComplete(taskId, "soumya");
      const taskToComplete = tasks.find(t => t.id === taskId);
      if (taskToComplete) {
        // Place newest completed at the top
        setCompletedTasks(prev => [taskToComplete, ...prev]);
        setTasks(prev => prev.filter(t => t.id !== taskId));
      }
    } catch (error) {
      console.error("Error completing task:", error);
    }
  };

  const toggleCompletedTask = (taskId: number) => {
    setCompletedTasks(prev => prev.filter(t => t.id !== taskId));
  };

  const approveSuggestion = async (suggestionId: number) => {
    setIsUpdatingSuggestion(true);
    try {
      await Promise.resolve(onSuggestionApprove(suggestionId));
      await loadTasks();
    } catch (error) {
      console.error("Error approving suggestion:", error);
    } finally {
      setIsUpdatingSuggestion(false);
    }
  };

  const rejectSuggestion = async (suggestionId: number) => {
    setIsUpdatingSuggestion(true);
    try {
      await Promise.resolve(onSuggestionReject(suggestionId));
    } catch (error) {
      console.error("Error rejecting suggestion:", error);
    } finally {
      setIsUpdatingSuggestion(false);
    }
  };

  if (!isOpen) return null;

  return (
        <div className="fixed inset-0 bg-black/40 backdrop-blur-sm z-50 flex items-center justify-center p-2 sm:p-4" onClick={onClose}>
      <div className="bg-black/95 backdrop-blur-xl border border-white/20 rounded-2xl w-full max-w-md h-[80vh] max-h-[80vh] shadow-2xl flex flex-col" onClick={(e) => e.stopPropagation()}>
        {/* Header */}
        <div className="flex items-center justify-between p-3 sm:p-4 border-b border-white/20">
          <h2 className="text-lg sm:text-xl font-semibold text-white">Tasks</h2>
          <button
            onClick={onClose}
            className="p-1.5 sm:p-2 text-white/60 hover:text-white hover:bg-white/10 rounded-lg transition-colors"
          >
            <X size={18} className="sm:w-5 sm:h-5" />
          </button>
        </div>

        {/* Add Task Form */}
        <div className="p-3 sm:p-4 border-b border-white/20">
          <div className="flex gap-2">
            <input
              type="text"
              value={newTask}
              onChange={(e) => setNewTask(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && addTask()}
              placeholder="Add a new task..."
              className="flex-1 bg-white/10 border border-white/20 rounded-lg px-3 py-2 text-white placeholder:text-white/40 focus:outline-none focus:ring-2 focus:ring-white/20 text-sm sm:text-base"
            />
            <button
              onClick={addTask}
              disabled={!newTask.trim()}
              className="px-3 py-2 bg-white/20 text-white rounded-lg hover:bg-white/30 disabled:opacity-50 disabled:cursor-not-allowed transition-colors text-sm sm:text-base"
            >
              <Plus size={16} className="sm:w-5 sm:h-5" />
            </button>
          </div>
        </div>

        {/* Tasks List and Completed inside a single scroll area */}
        <div className="flex-1 overflow-y-auto p-3 sm:p-4 scrollbar" style={{ maxHeight: 'calc(80vh - 120px)' }}>
          {isLoading ? (
            <div className="text-center py-8">
              <div className="w-6 h-6 border-2 border-white/30 border-t-white rounded-full animate-spin mx-auto mb-3"></div>
              <p className="text-white/60 text-sm">Loading tasks...</p>
            </div>
          ) : (
            <div className="space-y-4">
              {/* Suggested Tasks */}
              {suggestions.length > 0 && (
                <div className="bg-white/5 border border-white/15 rounded-xl p-3 sm:p-4">
                  <div className="flex items-center justify-between mb-3">
                    <h3 className="text-sm sm:text-base font-semibold text-white/80">Suggestions ({suggestions.length})</h3>
                    {isUpdatingSuggestion && (
                      <div className="text-xs text-white/50 flex items-center gap-2">
                        <span className="w-3 h-3 border-2 border-white/40 border-t-white/90 rounded-full animate-spin" />
                        Updating...
                      </div>
                    )}
                  </div>
                  <div className="space-y-2">
                    {suggestions.map((suggestion) => (
                      <div key={suggestion.id} className="bg-black/40 border border-white/10 rounded-lg p-3 sm:p-4">
                        <div className="flex items-start justify-between gap-3">
                          <div className="flex-1 min-w-0">
                            <p className="text-sm sm:text-base text-white/90 break-words">{suggestion.content}</p>
                            <div className="mt-1 text-xs text-white/50 space-x-3">
                              <span>Priority: {suggestion.priority}</span>
                              <span>Confidence: {(suggestion.confidence * 100).toFixed(0)}%</span>
                              {suggestion.due_text && (
                                <span>Due: {suggestion.due_text}</span>
                              )}
                            </div>
                            {suggestion.reason && (
                              <p className="text-xs text-white/40 mt-2 leading-snug">Reason: {suggestion.reason}</p>
                            )}
                          </div>
                          <div className="flex flex-col gap-2">
                            <button
                              onClick={() => approveSuggestion(suggestion.id)}
                              className="px-3 py-1.5 rounded-lg bg-white/20 hover:bg-white/30 text-white text-xs"
                              disabled={isUpdatingSuggestion}
                            >
                              Add
                            </button>
                            <button
                              onClick={() => rejectSuggestion(suggestion.id)}
                              className="px-3 py-1.5 rounded-lg bg-white/10 hover:bg-white/20 text-white/70 text-xs"
                              disabled={isUpdatingSuggestion}
                            >
                              Dismiss
                            </button>
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
              {/* Open Tasks */}
              {tasks.length === 0 ? (
                <div className="text-center py-8">
                  <p className="text-white/60 text-sm">No tasks yet. Add one above!</p>
                  {/* Test content for scrollbar visibility */}
                  <div className="mt-8 space-y-2">
                    {Array.from({ length: 15 }, (_, i) => (
                      <div key={i} className="flex items-center gap-3 p-3 bg-white/5 border border-white/10 rounded-lg">
                        <div className="w-5 h-5 rounded-full border-2 border-white/30 flex items-center justify-center">
                          <span className="text-xs text-white/60">○</span>
                        </div>
                        <div className="flex-1">
                          <p className="text-sm text-white/90">Test Task {i + 1}</p>
                          <p className="text-xs text-white/50">This is test content to check scrollbar visibility</p>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              ) : (
                <div className="space-y-2">
                  {tasks.map((task) => (
                    <div
                      key={task.id}
                      className="flex items-center gap-3 p-3 sm:p-4 bg-white/5 border border-white/10 rounded-lg hover:bg-white/10 transition-colors"
                    >
                      <button
                        onClick={() => completeTask(task.id)}
                        className="w-5 h-5 sm:w-6 sm:h-6 rounded-full border-2 border-white/30 hover:border-white/50 transition-colors flex items-center justify-center"
                      >
                        <Check size={12} className="sm:w-4 sm:h-4 text-white/60" />
                      </button>
                      <div className="flex-1 min-w-0">
                        <p className="text-sm sm:text-base text-white/90 break-words">{task.content}</p>
                        {task.due_ts && (
                          <p className="text-xs text-white/50 mt-1">
                            Due: {new Date(task.due_ts * 1000).toLocaleDateString()}
                          </p>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              )}

              {/* Completed Tasks moved inside scroll area */}
              {completedTasks.length > 0 && (
                <div className="border-t border-white/20 pt-3 sm:pt-4">
                  <h3 className="text-sm sm:text-base font-medium text-white/70 mb-3">Completed ({completedTasks.length})</h3>
                  <div className="space-y-2">
                    {completedTasks.map((task) => (
                      <div
                        key={task.id}
                        className="flex items-center gap-3 p-2 sm:p-3 bg-white/5 border border-white/10 rounded-lg opacity-60"
                      >
                        <div className="w-5 h-5 sm:w-6 sm:h-6 rounded-full bg-green-500/20 border border-green-500/30 flex items-center justify-center">
                          <Check size={12} className="sm:w-4 sm:h-4 text-green-400" />
                        </div>
                        <div className="flex-1 min-w-0">
                          <p className="text-xs sm:text-sm text-white/60 line-through break-words">{task.content}</p>
                        </div>
                        <button
                          onClick={() => toggleCompletedTask(task.id)}
                          className="text-xs text-white/40 hover:text-white/60 transition-colors"
                        >
                          Undo
                        </button>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
