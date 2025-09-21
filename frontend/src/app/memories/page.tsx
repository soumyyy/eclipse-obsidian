"use client";

import { useState, useEffect } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { 
  Trash2, 
  Edit, 
  Save, 
  X, 
  RefreshCw,
  ArrowLeft
} from "lucide-react";
import { getBackendUrl } from "@/utils/config";
import { useRouter } from "next/navigation";

interface Memory {
  id: number;
  content: string;
  type: string;
  created_at: string;
  priority: number;
  confidence: number;
}

interface MaintenanceStats {
  consolidations: number;
  enhancements: number;
  total_memories: number;
}

export default function MemoriesPage() {
  const router = useRouter();
  const [memories, setMemories] = useState<Memory[]>([]);
  const [searchTerm, setSearchTerm] = useState("");
  const [editingId, setEditingId] = useState<number | null>(null);
  const [editContent, setEditContent] = useState("");
  const [isMaintenanceRunning, setIsMaintenanceRunning] = useState(false);
  const [maintenanceStats, setMaintenanceStats] = useState<MaintenanceStats | null>(null);
  const [newMemoryContent, setNewMemoryContent] = useState("");
  const [creatingMemory, setCreatingMemory] = useState(false);
  const [createFeedback, setCreateFeedback] = useState<string | null>(null);

  useEffect(() => {
    fetchMemories();
  }, []);

  const fetchMemories = async () => {
    try {
      const response = await fetch(`${getBackendUrl()}/memories?user_id=soumya`, {
        headers: {
          'X-API-Key': process.env.NEXT_PUBLIC_BACKEND_TOKEN || ''
        }
      });
      if (response.ok) {
        const data = await response.json();
        setMemories(data.items || []);
      }
    } catch (error) {
      console.error("Error fetching memories:", error);
    }
  };

  const runMemoryMaintenance = async () => {
    setIsMaintenanceRunning(true);
    try {
      const response = await fetch(`${getBackendUrl()}/admin/memory/maintenance`, { 
        method: "POST",
        headers: {
          'X-API-Key': process.env.NEXT_PUBLIC_BACKEND_TOKEN || ''
        }
      });
      const data = await response.json();
      if (response.ok && data?.ok) {
        setMaintenanceStats(data.stats);
        setTimeout(() => fetchMemories(), 1000);
      } else {
        throw new Error(data?.error || "Maintenance failed");
      }
    } catch (error: unknown) {
      const errorMessage = error instanceof Error ? error.message : 'Unknown error occurred';
      console.error("Memory maintenance error:", errorMessage);
    } finally {
      setIsMaintenanceRunning(false);
    }
  };

  const deleteMemory = async (memoryId: number) => {
    try {
      const response = await fetch(`${getBackendUrl()}/memories/${memoryId}`, {
        method: "DELETE",
        headers: {
          'X-API-Key': process.env.NEXT_PUBLIC_BACKEND_TOKEN || ''
        }
      });
      
      if (response.ok) {
        // Remove the deleted memory from the local state
        setMemories(memories.filter(memory => memory.id !== memoryId));
      } else {
        const data = await response.json();
        throw new Error(data?.error || "Failed to delete memory");
      }
    } catch (error: unknown) {
      const errorMessage = error instanceof Error ? error.message : 'Unknown error occurred';
      console.error("Error deleting memory:", errorMessage);
      alert(`Failed to delete memory: ${errorMessage}`);
    }
  };

  const saveMemory = async (memoryId: number, newContent: string) => {
    try {
      const response = await fetch(`${getBackendUrl()}/memories/${memoryId}`, {
        method: "POST",
        headers: {
          'Content-Type': 'application/json',
          'X-API-Key': process.env.NEXT_PUBLIC_BACKEND_TOKEN || ''
        },
        body: JSON.stringify({
          user_id: "soumya",
          content: newContent
        })
      });
      
      if (response.ok) {
        // Update the memory in local state
        setMemories(memories.map(memory => 
          memory.id === memoryId 
            ? { ...memory, content: newContent }
            : memory
        ));
        setEditingId(null);
        setEditContent("");
      } else {
        const data = await response.json();
        throw new Error(data?.error || "Failed to update memory");
      }
    } catch (error: unknown) {
      const errorMessage = error instanceof Error ? error.message : 'Unknown error occurred';
      console.error("Error updating memory:", errorMessage);
      alert(`Failed to update memory: ${errorMessage}`);
    }
  };

  const createMemory = async () => {
    const content = newMemoryContent.trim();
    if (!content || creatingMemory) return;

    setCreatingMemory(true);
    setCreateFeedback(null);

    try {
      const body = new URLSearchParams({
        user_id: "soumya",
        content,
        memory_type: "note",
        source: "manual"
      });

      const response = await fetch(`${getBackendUrl()}/memories/create`, {
        method: "POST",
        headers: {
          'Content-Type': 'application/x-www-form-urlencoded',
          'X-API-Key': process.env.NEXT_PUBLIC_BACKEND_TOKEN || ''
        },
        body: body.toString()
      });

      const data = await response.json().catch(() => ({} as Record<string, unknown>));
      const ok = typeof data?.ok === 'boolean' ? data.ok : response.ok;
      if (!ok) {
        const detail = (data?.detail || data?.error || data?.message || 'Failed to create memory') as string;
        throw new Error(detail);
      }

      setNewMemoryContent("");
      setCreateFeedback("Memory saved.");
      await fetchMemories();
    } catch (error: unknown) {
      const errorMessage = error instanceof Error ? error.message : 'Unknown error occurred';
      console.error("Error creating memory:", errorMessage);
      setCreateFeedback(`Failed to save: ${errorMessage}`);
    } finally {
      setCreatingMemory(false);
      setTimeout(() => setCreateFeedback(null), 4000);
    }
  };

  const filteredMemories = memories.filter(memory =>
    (memory.content || '').toLowerCase().includes(searchTerm.toLowerCase()) ||
    (memory.type || '').toLowerCase().includes(searchTerm.toLowerCase())
  );

  const getPriorityColor = (priority: number) => {
    switch (priority) {
      case 1: return "bg-red-500/20 text-red-300 border-red-500/30";
      case 2: return "bg-yellow-500/20 text-yellow-300 border-yellow-500/30";
      case 3: return "bg-gray-800 text-gray-300 border-gray-600";
      default: return "bg-gray-700 text-gray-300 border-gray-600";
    }
  };

  return (
    <div className="min-h-screen bg-black text-white p-4 sm:p-6">
      <div className="max-w-5xl mx-auto">
        {/* Header */}
        <div className="mb-6 sm:mb-8 space-y-3">
          <div className="flex items-center justify-between gap-3">
            <div className="flex items-start gap-2">
              <button
                type="button"
                onClick={() => router.back()}
                className="sm:hidden inline-flex items-center justify-center w-9 h-9 rounded-full border border-white/15 text-white/70 hover:text-white hover:bg-white/10 transition-colors"
                aria-label="Go back"
              >
                <ArrowLeft className="w-3 h-3" />
              </button>
              <div>
                <h1 className="text-2xl sm:text-3xl font-semibold text-white">Memories</h1>
                {/* <p className="text-white/50 text-xs sm:text-sm mt-1">Manage your assistant&apos;s knowledge base</p> */}
              </div>
            </div>

            <Button
              onClick={runMemoryMaintenance}
              disabled={isMaintenanceRunning}
              className="bg-white/10 hover:bg-white/20 text-white px-4 py-2 rounded-xl transition-colors border border-white/20"
            >
              {isMaintenanceRunning ? (
                <>
                  <RefreshCw className="w-4 h-4 mr-2 animate-spin" />
                  Running...
                </>
              ) : (
                <>
                  <RefreshCw className="w-4 h-4 mr-2" />
                  Maintain
                </>
              )}
            </Button>
          </div>

          {maintenanceStats && (
            <div className="bg-white/5 rounded-xl p-3 border border-white/10">
              <div className="text-xs text-white/60 mb-1">Last Maintenance</div>
              <div className="text-sm text-white/80">
                <span className="text-green-400">{maintenanceStats.consolidations}</span> merged · {" "}
                <span className="text-white/60">{maintenanceStats.enhancements}</span> enhanced
              </div>
            </div>
          )}
        </div>

        {/* Quick Add Memory */}
        <div className="mb-4 bg-white/5 border border-white/10 rounded-2xl p-3 sm:p-4">
          <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:gap-4">
            <textarea
              value={newMemoryContent}
              onChange={(e) => setNewMemoryContent(e.target.value)}
              placeholder="Capture a fact, preference, or lesson to remember"
              rows={3}
              className="w-full bg-black/30 border border-white/10 rounded-xl p-2.5 text-sm text-white placeholder-white/40 focus:border-white/20 focus:ring-white/10 resize-none"
            />
            <div className="flex sm:flex-col gap-2 sm:gap-3 w-full sm:w-auto">
              <Button
                onClick={createMemory}
                disabled={creatingMemory || newMemoryContent.trim().length === 0}
                className="bg-white/15 hover:bg-white/25 text-white px-4 py-2 rounded-xl transition-colors border border-white/20 w-full sm:w-auto"
              >
                {creatingMemory ? (
                  <>
                    <RefreshCw className="w-4 h-4 mr-2 animate-spin" />
                    Saving...
                  </>
                ) : (
                  <span>Remember</span>
                )}
              </Button>
            </div>
          </div>
          {createFeedback && (
            <div className="mt-2 text-xs text-white/60">
              {createFeedback}
            </div>
          )}
        </div>

        {/* Memories Content */}
        <div className="w-full">
          <div className="bg-black border border-white/10 rounded-2xl p-2 sm:p-3">
            <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 mb-3">
              <h2 className="text-base sm:text-lg font-medium text-white">
                Memories ({filteredMemories.length})
              </h2>
              <div className="relative w-full sm:w-64">
                <Input
                  placeholder="Search memories..."
                  value={searchTerm}
                  onChange={(e) => setSearchTerm(e.target.value)}
                  className="h-9 bg-white/5 border-white/10 text-white placeholder-white/40 focus:border-white/20 focus:ring-white/10 rounded-lg"
                />
              </div>
            </div>
            
            {filteredMemories.length === 0 ? (
              <div className="text-center py-8 text-gray-400">
                <p className="text-sm font-medium">No memories found</p>
                <p className="text-xs">Try adjusting your search or create new memories through chat</p>
              </div>
            ) : (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 sm:gap-3">
                {filteredMemories.map((memory) => (
                  <div
                    key={memory.id}
                    className="group bg-white/5 border border-white/10 rounded-xl p-2 sm:p-3 hover:bg-white/10 transition-colors"
                  >
                    {editingId === memory.id ? (
                      <div className="space-y-2">
                        <textarea
                          value={editContent}
                          onChange={(e) => setEditContent(e.target.value)}
                          className="w-full bg-black/40 border border-white/10 rounded-xl p-2.5 text-white placeholder-white/40 focus:border-white/20 focus:ring-white/10 resize-none"
                          rows={3}
                        />
                        <div className="flex items-center gap-2">
                          <Button
                            onClick={() => {
                              saveMemory(memory.id, editContent);
                            }}
                            size="sm"
                            className="bg-white/15 hover:bg-white/25 text-white px-2.5 py-1.5 rounded-xl transition-colors"
                          >
                            <Save className="w-4 h-4 mr-2" />
                            Save
                          </Button>
                          <Button
                            onClick={() => {
                              setEditingId(null);
                              setEditContent("");
                            }}
                            size="sm"
                            variant="ghost"
                            className="text-white/60 hover:text-white hover:bg-white/10 px-2.5 py-1.5 rounded-xl transition-colors"
                          >
                            <X className="w-4 h-4 mr-2" />
                            Cancel
                          </Button>
                        </div>
                      </div>
                    ) : (
                      <div>
                        <div className="flex items-start justify-between mb-1.5">
                          <Badge className={getPriorityColor(memory.priority || 0)}>
                            {memory.type || 'unknown'}
                          </Badge>
                          <div className="flex items-center gap-0.5">
                            <button
                              onClick={() => {
                                setEditingId(memory.id);
                                setEditContent(memory.content || '');
                              }}
                              className="p-0.5 text-white/60 hover:text-white hover:bg-white/10 rounded-lg transition-colors"
                              aria-label="Edit"
                            >
                              <Edit className="w-4 h-4" />
                            </button>
                            <button
                              onClick={() => {
                                if (confirm('Delete this memory?')) deleteMemory(memory.id);
                              }}
                              className="p-0.5 text-red-400/80 hover:text-red-400 hover:bg-red-500/10 rounded-lg transition-colors"
                              aria-label="Delete"
                            >
                              <Trash2 className="w-4 h-4" />
                            </button>
                          </div>
                        </div>
                        
                        <p className="text-white/90 leading-relaxed text-sm">{memory.content || 'No content'}</p>
                        
                        <div className="mt-2 flex items-center justify-between">
                          <span className="text-[11px] text-white/40">{memory.created_at || 'Unknown date'}</span>
                          <span className="text-[11px] text-white/40">conf {Math.round((memory.confidence ?? 0) * 100)}%</span>
                        </div>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
