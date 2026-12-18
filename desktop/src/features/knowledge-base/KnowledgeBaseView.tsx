import { BookOpen, Edit3, Plus, RefreshCw, Search, Sparkles, Trash2, Upload } from 'lucide-react';
import { useState } from 'react';
import { api } from '../../services/api';
import { useCopilotStore } from '../../stores/useCopilotStore';
import type { ProjectProfile, RetrievalHit } from '../../types';

export function KnowledgeBaseView() {
  const documents = useCopilotStore((s) => s.documents);
  const profiles = useCopilotStore((s) => s.profiles);
  const refreshKnowledge = useCopilotStore((s) => s.refreshKnowledge);

  const [docCategory, setDocCategory] = useState<'resume' | 'job_description' | 'project' | 'general'>('resume');
  const [uploading, setUploading] = useState(false);
  const [extractingDocId, setExtractingDocId] = useState<string | null>(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [searchQuery, setSearchQuery] = useState('');
  const [searchHits, setSearchHits] = useState<RetrievalHit[]>([]);
  const [editingProfile, setEditingProfile] = useState<ProjectProfile | null>(null);
  const [creatingNew, setCreatingNew] = useState(false);

  const [formState, setFormState] = useState({
    name: '',
    domain: '',
    cloud_platform: '',
    business_problem: '',
    implemented: '',
    proposed: '',
    workflow: '',
    focus: '',
    accuracy: '',
  });

  const handleFileInput = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploading(true);
    setStatusMsg(null);
    try {
      const doc = await api.uploadDocument(file, docCategory, file.name);
      await refreshKnowledge();
      if (doc.extracted_projects_count && doc.extracted_projects_count > 0) {
        setStatusMsg(
          `Indexed '${doc.filename}' (${doc.chunk_count} chunks) and auto-extracted ${doc.extracted_projects_count} project(s) into Project Knowledge: ${(doc.extracted_project_names || []).join(', ')}.`
        );
      } else if (doc.project_extraction_status === 'skipped_no_openai') {
        setStatusMsg(
          `Indexed '${doc.filename}' (${doc.chunk_count} chunks). Configure your OpenAI API key in Settings, then click Extract Projects to auto-populate Project Knowledge.`
        );
      } else {
        setStatusMsg(`Indexed '${doc.filename}' (${doc.chunk_count} chunks · ${doc.index_status}).`);
      }
    } catch (err) {
      setStatusMsg(`Upload error: ${err instanceof Error ? err.message : String(err)}`);
    } finally {
      setUploading(false);
      e.target.value = '';
    }
  };

  const handleExtractProjects = async (documentId: string, label: string) => {
    setExtractingDocId(documentId);
    setStatusMsg(null);
    try {
      const res = await api.extractProjects(documentId);
      await refreshKnowledge();
      if (res.extracted_projects_count > 0) {
        setStatusMsg(
          `Extracted ${res.extracted_projects_count} project(s) from '${label}': ${res.extracted_project_names.join(', ')}.`
        );
      } else if (res.status === 'skipped_no_openai') {
        setStatusMsg('Configure your OpenAI API Key in Settings first to extract projects from your Resume.');
      } else {
        setStatusMsg(`No separate project blocks detected in '${label}'. You can add projects manually via + Add Project.`);
      }
    } catch (err) {
      setStatusMsg(`Extraction error: ${err instanceof Error ? err.message : String(err)}`);
    } finally {
      setExtractingDocId(null);
    }
  };

  const handleSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!searchQuery.trim()) return;
    const hits = await api.searchKnowledge(searchQuery.trim(), 6);
    setSearchHits(hits);
  };

  const openEditor = (p: ProjectProfile) => {
    setCreatingNew(false);
    setEditingProfile(p);
    setFormState({
      name: p.name,
      domain: p.domain,
      cloud_platform: p.cloud_platform,
      business_problem: p.business_problem,
      implemented: p.implemented_architecture_json.join('\n'),
      proposed: p.proposed_architecture_json.join('\n'),
      workflow: p.main_workflow_json.join('\n'),
      focus: p.interview_focus_json.join('\n'),
      accuracy: p.source_accuracy_notes,
    });
  };

  const openNewProfile = () => {
    setEditingProfile(null);
    setCreatingNew(true);
    setFormState({
      name: '',
      domain: '',
      cloud_platform: '',
      business_problem: '',
      implemented: '',
      proposed: '',
      workflow: '',
      focus: '',
      accuracy: '',
    });
  };

  const saveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    const toLines = (s: string) =>
      s
        .split('\n')
        .map((l) => l.trim())
        .filter(Boolean);

    const payload = {
      name: formState.name,
      domain: formState.domain,
      cloud_platform: formState.cloud_platform,
      business_problem: formState.business_problem,
      implemented_architecture_json: toLines(formState.implemented),
      proposed_architecture_json: toLines(formState.proposed),
      main_workflow_json: toLines(formState.workflow),
      interview_focus_json: toLines(formState.focus),
      source_accuracy_notes: formState.accuracy,
    };

    if (editingProfile) {
      await api.updateProfile(editingProfile.id, payload);
      setStatusMsg(`Updated project '${payload.name}' in Knowledge Base.`);
    } else {
      await api.createProfile(payload);
      setStatusMsg(`Added project '${payload.name}' to Knowledge Base and indexed it for AI interviews.`);
    }
    setEditingProfile(null);
    setCreatingNew(false);
    await refreshKnowledge();
  };

  return (
    <div className="scroll-area stack-md">
      {statusMsg && (
        <div className="card" style={{ borderColor: 'var(--accent-cyan)', padding: '8px 12px' }}>
          <span>{statusMsg}</span>
        </div>
      )}

      <div className="grid-2">
        {/* Upload Documents */}
        <div className="card stack-md">
          <div className="card-header" style={{ marginBottom: 0 }}>
            <h3 className="card-title">Ingest Resume, JD &amp; Documents (PDF / DOCX / MD)</h3>
            <button
              type="button"
              className="btn btn-sm"
              onClick={() =>
                void api.reindexAll().then((r) => {
                  setStatusMsg(
                    `Re-indexed ${r.documents_reindexed} docs & ${r.profiles_embedded} embedded profiles.`
                  );
                  return refreshKnowledge();
                })
              }
            >
              <RefreshCw size={12} /> Re-index All
            </button>
          </div>

          <div className="row">
            <select
              className="select"
              style={{ width: 170 }}
              value={docCategory}
              onChange={(e) => setDocCategory(e.target.value as typeof docCategory)}
            >
              <option value="resume">Resume / CV</option>
              <option value="job_description">Job Description</option>
              <option value="project">Project Doc</option>
              <option value="general">General Reference</option>
            </select>

            <label className="btn btn-primary" style={{ cursor: 'pointer' }}>
              <Upload size={13} />
              {uploading ? 'Indexing...' : 'Upload PDF / DOCX'}
              <input
                type="file"
                accept=".pdf,.docx,.md,.txt"
                style={{ display: 'none' }}
                disabled={uploading}
                onChange={(e) => void handleFileInput(e)}
              />
            </label>
          </div>

          <div className="stack-sm">
            {documents.length === 0 ? (
              <div className="muted">No documents uploaded yet. Upload your CV or target JD above.</div>
            ) : (
              documents.map((d) => {
                const skills = Array.isArray(d.extracted_metadata_json?.skills_detected)
                  ? (d.extracted_metadata_json?.skills_detected as string[])
                  : Array.isArray(d.extracted_metadata_json?.required_skills)
                    ? (d.extracted_metadata_json?.required_skills as string[])
                    : [];
                return (
                  <div
                    key={d.id}
                    style={{
                      padding: '8px 10px',
                      borderRadius: 8,
                      background: 'rgba(9, 14, 25, 0.65)',
                      border: '1px solid var(--border-subtle)',
                    }}
                  >
                    <div className="row-between">
                      <div>
                        <strong>{d.title}</strong>{' '}
                        <span className="pill">{d.doc_category}</span>{' '}
                        <span className="pill pill-emerald">{d.chunk_count} chunks</span>
                      </div>
                      <div className="row">
                        {(d.doc_category === 'resume' || d.doc_category === 'project') && (
                          <button
                            type="button"
                            className="btn btn-sm"
                            style={{ padding: '2px 7px', fontSize: 10.5 }}
                            disabled={extractingDocId === d.id}
                            title="Use AI to extract projects from this document into Project Knowledge"
                            onClick={() => void handleExtractProjects(d.id, d.title)}
                          >
                            <Sparkles size={11} />
                            {extractingDocId === d.id ? 'Extracting...' : 'Extract Projects'}
                          </button>
                        )}
                        <button
                          type="button"
                          className="icon-btn"
                          title="Re-index document"
                          onClick={() =>
                            void api.reindexDocument(d.id).then(() => refreshKnowledge())
                          }
                        >
                          <RefreshCw size={12} />
                        </button>
                        <button
                          type="button"
                          className="icon-btn"
                          title="Delete document"
                          onClick={() =>
                            void api.deleteDocument(d.id).then(() => refreshKnowledge())
                          }
                        >
                          <Trash2 size={12} />
                        </button>
                      </div>
                    </div>
                    <div className="muted" style={{ fontSize: 11, marginTop: 3 }}>
                      {d.filename} · status: {d.index_status}
                    </div>
                    {skills.length > 0 && (
                      <div className="row" style={{ flexWrap: 'wrap', marginTop: 5 }}>
                        {skills.slice(0, 10).map((sk) => (
                          <span key={sk} className="pill pill-cyan">
                            {sk}
                          </span>
                        ))}
                      </div>
                    )}
                  </div>
                );
              })
            )}
          </div>
        </div>

        {/* RAG Search Playground */}
        <div className="card stack-md">
          <div className="stack-sm" style={{ gap: 2 }}>
            <h3 className="card-title">Knowledge Search (Test What AI Retrieves)</h3>
            <div className="muted" style={{ fontSize: 11.5 }}>
              Test which chunks from your uploaded Resume, Job Description, and Project Knowledge
              match any skill or topic in ChromaDB.
            </div>
          </div>
          <form onSubmit={(e) => void handleSearch(e)} className="row">
            <input
              className="input"
              placeholder="Search skills, projects, architecture, cloud platforms, or requirements..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
            />
            <button type="submit" className="btn btn-primary btn-sm">
              <Search size={12} /> Search
            </button>
          </form>

          <div className="stack-sm">
            {searchHits.length === 0 ? (
              <div className="muted" style={{ fontSize: 12 }}>
                Enter any topic or skill above to inspect matching chunks and similarity scores from
                your local ChromaDB knowledge index.
              </div>
            ) : (
              searchHits.map((hit) => (
              <div
                key={hit.chunk_id}
                style={{
                  padding: '8px 10px',
                  borderRadius: 8,
                  background: 'rgba(9, 14, 25, 0.65)',
                  border: '1px solid var(--border-subtle)',
                }}
              >
                <div className="row-between">
                  <strong>{hit.title}</strong>
                  <span className="pill pill-indigo">
                    {hit.source_type} · {Math.round(hit.similarity_score * 100)}%
                  </span>
                </div>
                <div className="muted" style={{ marginTop: 4 }}>
                  {hit.content.slice(0, 260)}...
                </div>
              </div>
              ))
            )}
          </div>
        </div>
      </div>

      {/* Dynamic & Editable Project Knowledge */}
      <div className="card stack-md">
        <div className="card-header" style={{ marginBottom: 0 }}>
          <div className="row">
            <BookOpen size={15} color="var(--accent-emerald)" />
            <h3 className="card-title">
              Project Knowledge ({profiles.length}) — Extracted from Resume or Added Manually
            </h3>
          </div>
          <button type="button" className="btn btn-sm btn-primary" onClick={openNewProfile}>
            <Plus size={12} /> Add Project
          </button>
        </div>

        {(editingProfile || creatingNew) && (
          <form
            onSubmit={(e) => void saveProfile(e)}
            className="card stack-sm"
            style={{ borderColor: 'var(--accent-cyan)', background: 'rgba(9, 14, 25, 0.9)' }}
          >
            <div className="row-between">
              <strong>
                {creatingNew ? 'Add Project to Knowledge Base' : `Edit Project: ${editingProfile?.name}`}
              </strong>
              <button
                type="button"
                className="btn btn-sm"
                onClick={() => {
                  setEditingProfile(null);
                  setCreatingNew(false);
                }}
              >
                Cancel
              </button>
            </div>
            <div className="grid-3">
              <div>
                <label className="label">Name</label>
                <input
                  className="input"
                  value={formState.name}
                  onChange={(e) => setFormState({ ...formState, name: e.target.value })}
                  required
                />
              </div>
              <div>
                <label className="label">Domain</label>
                <input
                  className="input"
                  value={formState.domain}
                  onChange={(e) => setFormState({ ...formState, domain: e.target.value })}
                  required
                />
              </div>
              <div>
                <label className="label">Cloud / Platform</label>
                <input
                  className="input"
                  value={formState.cloud_platform}
                  onChange={(e) => setFormState({ ...formState, cloud_platform: e.target.value })}
                  required
                />
              </div>
            </div>
            <div>
              <label className="label">Business Problem</label>
              <textarea
                className="textarea"
                value={formState.business_problem}
                onChange={(e) => setFormState({ ...formState, business_problem: e.target.value })}
                required
              />
            </div>
            <div className="grid-2">
              <div>
                <label className="label">Implemented Architecture (one per line)</label>
                <textarea
                  className="textarea"
                  value={formState.implemented}
                  onChange={(e) => setFormState({ ...formState, implemented: e.target.value })}
                />
              </div>
              <div>
                <label className="label">Proposed / Target Architecture (one per line)</label>
                <textarea
                  className="textarea"
                  value={formState.proposed}
                  onChange={(e) => setFormState({ ...formState, proposed: e.target.value })}
                />
              </div>
            </div>
            <div className="grid-2">
              <div>
                <label className="label">Main Workflow Steps (one per line)</label>
                <textarea
                  className="textarea"
                  value={formState.workflow}
                  onChange={(e) => setFormState({ ...formState, workflow: e.target.value })}
                />
              </div>
              <div>
                <label className="label">Interview Focus Topics (one per line)</label>
                <textarea
                  className="textarea"
                  value={formState.focus}
                  onChange={(e) => setFormState({ ...formState, focus: e.target.value })}
                />
              </div>
            </div>
            <div>
              <label className="label">Source Accuracy &amp; Truthfulness Boundaries</label>
              <input
                className="input"
                value={formState.accuracy}
                onChange={(e) => setFormState({ ...formState, accuracy: e.target.value })}
              />
            </div>
            <button type="submit" className="btn btn-primary" style={{ alignSelf: 'flex-start' }}>
              Save &amp; Index Project
            </button>
          </form>
        )}

        {profiles.length === 0 ? (
          <div
            className="card stack-sm"
            style={{ background: 'rgba(9, 14, 25, 0.55)', padding: 14 }}
          >
            <strong>No Projects in Knowledge Base Yet</strong>
            <div className="muted">
              Upload your <strong>Resume / CV</strong> above and the AI will automatically identify your
              projects here, or click <strong>+ Add Project</strong> to enter a project manually as a
              grounded knowledge source for questions and answer grading.
            </div>
            <div className="row" style={{ flexWrap: 'wrap' }}>
              <button type="button" className="btn btn-sm btn-primary" onClick={openNewProfile}>
                <Plus size={12} /> Add Project
              </button>
              {documents.find((d) => d.doc_category === 'resume') && (
                <button
                  type="button"
                  className="btn btn-sm"
                  disabled={extractingDocId !== null}
                  onClick={() => {
                    const resumeDoc = documents.find((d) => d.doc_category === 'resume');
                    if (resumeDoc) void handleExtractProjects(resumeDoc.id, resumeDoc.title);
                  }}
                >
                  <Sparkles size={12} /> Extract Projects from Uploaded Resume
                </button>
              )}
            </div>
          </div>
        ) : (
        <div className="grid-2">
          {profiles.map((p) => (
            <div
              key={p.id}
              className="card stack-sm"
              style={{ background: 'rgba(9, 14, 25, 0.7)' }}
            >
              <div className="row-between">
                <div>
                  <strong style={{ fontSize: 13.5 }}>{p.name}</strong>
                  <div className="muted" style={{ fontSize: 11 }}>
                    {p.domain} · {p.cloud_platform}
                  </div>
                </div>
                <div className="row">
                  <button
                    type="button"
                    className="icon-btn"
                    title="Edit project"
                    onClick={() => openEditor(p)}
                  >
                    <Edit3 size={12} />
                  </button>
                  <button
                    type="button"
                    className="icon-btn"
                    title="Delete project"
                    onClick={() => void api.deleteProfile(p.id).then(() => refreshKnowledge())}
                  >
                    <Trash2 size={12} />
                  </button>
                </div>
              </div>
              <div style={{ fontSize: 12 }}>{p.business_problem}</div>
              <div>
                <span className="pill pill-emerald">
                  Implemented ({p.implemented_architecture_json.length})
                </span>{' '}
                {p.proposed_architecture_json.length > 0 && (
                  <span className="pill pill-amber">
                    Proposed ({p.proposed_architecture_json.length})
                  </span>
                )}
              </div>
              {p.implemented_architecture_json.length > 0 && (
                <div className="muted" style={{ fontSize: 11 }}>
                  <strong>Implemented:</strong> {p.implemented_architecture_json.slice(0, 3).join(' · ')}
                </div>
              )}
              {p.proposed_architecture_json.length > 0 && (
                <div className="muted" style={{ fontSize: 11, color: '#fcd34d' }}>
                  <strong>Boundary:</strong> {p.proposed_architecture_json[0]}
                </div>
              )}
            </div>
          ))}
        </div>
        )}
      </div>
    </div>
  );
}
