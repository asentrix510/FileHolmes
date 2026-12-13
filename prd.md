# FileHolmes
## Product Requirements Document (PRD)

**Version:** 1.0  
**Project Type:** AI-Assisted File Intelligence & Automation System  
**Platform:** Windows-first, local web application  
**Development Approach:** Learning-first, incremental implementation  
**Primary Language:** Python  
**Frontend:** React + TypeScript  
**Backend:** FastAPI  
**Database:** SQLite  

---

# 1. Product Overview

## 1.1 Problem Statement

Modern computers accumulate large amounts of unorganized digital information over time.

Users frequently encounter:

- Thousands of files distributed across multiple directories.
- Duplicate documents and media.
- Poorly named files.
- Forgotten development projects.
- Difficulties locating specific information.
- Downloads folders containing unrelated files.
- Storage consumption without a clear understanding of its source.
- Important documents buried inside deeply nested directories.

Traditional file explorers primarily rely on directory navigation, filenames and manually applied filters.

They do not provide contextual understanding of the user's entire filesystem.

## 1.2 Proposed Solution

FileHolmes is a local-first AI-assisted file intelligence application that indexes a computer's filesystem, extracts information from supported documents, provides intelligent search capabilities, identifies organizational problems and recommends improvements.

Users interact with FileHolmes through a web dashboard and a natural-language assistant.

The system combines:

- Conventional filesystem programming.
- Metadata indexing.
- Information retrieval.
- Natural-language processing.
- Semantic search.
- Large Language Models.
- Rule-based automation.

AI is used only when semantic understanding, contextual reasoning or natural-language interaction provides a genuine advantage over conventional programming.

## 1.3 Product Vision

Build a personal digital information assistant that helps users understand, discover and organize everything stored on their computers.

## 1.4 Core Philosophy

1. Local-first: Personal files should remain on the user's computer by default.
2. Explainability: Every AI recommendation should have an understandable reason.
3. Safety: No destructive operation without explicit user approval.
4. Reliability: Deterministic algorithms should handle deterministic problems.
5. Incrementality: The application should not repeatedly process unchanged files.
6. Learning: Every major subsystem should have a documented technical explanation.

---

# 2. Goals and Non-Goals

## 2.1 Primary Goals

- Index all selected, accessible drives and directories.
- Maintain a structured filesystem metadata database.
- Identify file categories and development projects.
- Extract text from supported document formats.
- Implement keyword-based and semantic search.
- Provide a natural-language AI assistant.
- Identify duplicate files and storage inefficiencies.
- Generate contextual organization recommendations.
- Provide a modern, responsive dashboard.
- Ensure all file operations remain under user control.

## 2.2 Non-Goals

The initial product will NOT:

- Replace Windows File Explorer.
- Automatically delete files.
- Automatically reorganize the filesystem.
- Upload all documents to an external AI provider.
- Run unrestricted terminal commands.
- Implement a multi-agent architecture without a demonstrated need.
- Support every possible document and proprietary file format.
- Attempt to understand arbitrary binary files.

---

# 3. Target Users

### Primary User

An individual who has accumulated a large amount of digital information and wants to manage it more efficiently.

### Secondary Users

- Students managing academic resources.
- Software developers managing multiple projects.
- Researchers managing papers and datasets.
- Professionals managing documents and work files.
- Users who frequently download and store files.

---

# 4. Functional Requirements

## FR-01: Filesystem Discovery

The application must discover files and directories from selected filesystem locations.

Requirements:

- Detect available drives.
- Recursively traverse directories.
- Discover files and subdirectories.
- Capture absolute file paths.
- Handle permission errors.
- Handle inaccessible locations.
- Detect symbolic links and avoid recursive traversal.
- Exclude configured system directories.
- Support user-defined exclusion patterns.
- Display indexing progress.

Expected output:

A structured inventory of the accessible filesystem.

## FR-02: Metadata Extraction

For every discovered file, collect:

- File name.
- Absolute path.
- Extension.
- File size.
- Creation timestamp, where available.
- Modification timestamp.
- MIME type, where detectable.
- File category.
- Last indexed timestamp.
- Optional SHA-256 hash.

Metadata collection should not require opening or reading the entire file.

## FR-03: Incremental Indexing

The application must avoid unnecessary processing.

Requirements:

- Identify newly created files.
- Identify modified files.
- Identify deleted or inaccessible files.
- Skip unchanged files.
- Reprocess files when relevant metadata changes.
- Support manual rescanning.
- Maintain indexing status.

Initial implementation will use metadata comparison.

Later versions may use Windows filesystem notifications.

## FR-04: File Classification

Classify files using a hybrid approach.

### Rule-based classification

Examples:

- PDF → Document.
- JPG/PNG → Image.
- MP4/MKV → Video.
- ZIP/RAR → Archive.
- PY/CPP/JS → Source code.
- EXE/MSI → Installer.

### Contextual classification

For ambiguous documents, use extracted text and an optional local LLM to identify categories such as:

- Academic material.
- Research paper.
- Project documentation.
- Resume.
- Financial document.
- Personal document.

AI classification must be optional and should retain a confidence score and explanation.

## FR-05: Duplicate Detection

Identify identical files using cryptographic hashes.

Implementation:

1. Group files by size.
2. Ignore files that have no same-sized candidates.
3. Calculate SHA-256 for remaining candidates.
4. Group files with matching hashes.
5. Display duplicate groups.

Important distinction:

Matching filenames do not establish that two files are duplicates.

Matching file sizes do not establish that two files are duplicates.

Matching cryptographic hashes provide strong evidence of identical contents, subject to the limitations of hash-based verification.

The system must never automatically delete duplicates.

## FR-06: Document Extraction

Extract searchable text from supported formats.

Initial supported formats:

| Format | Library |
|---|---|
| PDF | PyMuPDF |
| DOCX | python-docx |
| XLSX | openpyxl |
| PPTX | python-pptx |
| TXT | Python file handling |
| Source code | Python file handling |

Requirements:

- Store extraction status.
- Handle corrupted files.
- Handle unsupported formats.
- Preserve document-to-file relationships.
- Split large documents into manageable chunks.
- Track extraction failures.
- Avoid executing document contents.

Scanned PDFs will initially be marked as requiring OCR. OCR can be introduced in a later milestone.

## FR-07: Keyword Search

Implement full-text search using SQLite FTS5.

Users should be able to search:

- Filenames.
- File extensions.
- Extracted document contents.
- Selected metadata fields.

Filters:

- File type.
- File size.
- Date modified.
- Directory.
- Category.

## FR-08: Semantic Search

Implement embedding-based retrieval.

Example query:

"Find the document containing my notes about CPU scheduling."

The system should identify semantically related content even if the exact phrase does not appear.

Requirements:

- Generate embeddings for document chunks.
- Store embeddings locally.
- Convert user queries into embeddings.
- Calculate similarity.
- Rank relevant chunks.
- Map results back to their original files.
- Display relevant excerpts.

Use keyword search and semantic search together rather than treating either as a complete replacement for the other.

## FR-09: AI Assistant

Provide a conversational interface for interacting with indexed information.

Example queries:

- Find my operating systems notes.
- Show all Python projects.
- Explain what this PDF contains.
- Find documents related to machine learning.
- Which folders consume the most storage?
- Identify potentially forgotten files.
- Suggest a better organization structure for Downloads.

The assistant should:

1. Interpret the user's request.
2. Identify the appropriate search or analysis operation.
3. Retrieve relevant information.
4. Generate a grounded response.
5. Include references to matching files.
6. Clearly indicate when information is unavailable.

The assistant must not invent file locations or document contents.

## FR-10: Organization Recommendations

Generate recommendations using filesystem metadata, extracted document information and AI reasoning.

Examples:

- Group related documents.
- Identify files that may belong to the same project.
- Suggest folder structures.
- Identify cluttered directories.
- Suggest duplicate cleanup.
- Identify large, old files for review.

Recommendations must include:

- Suggested action.
- Affected file paths.
- Reason.
- Confidence or evidence.
- Potential risks.

No operation should execute automatically.

## FR-11: Storage Analytics

Display:

- Total indexed files.
- Total indexed folders.
- Total indexed storage.
- Storage distribution by category.
- Largest files.
- Largest directories.
- Oldest files.
- File-type distribution.
- Duplicate storage estimates.

Storage calculations must be performed using conventional programming and database queries, not an LLM.

## FR-12: File Management Controls

Future versions may provide:

- Move file.
- Rename file.
- Create directory.
- Preview organization plans.
- Undo supported operations.
- Operation history.

Every operation must require explicit user approval.

---

# 5. System Architecture

## 5.1 High-Level Architecture

React Frontend
        |
        | HTTP / REST API
        |
FastAPI Backend
        |
        +-- Filesystem Scanner
        |
        +-- Metadata Manager
        |
        +-- Document Extraction
        |
        +-- Classification Engine
        |
        +-- Search Engine
        |
        +-- AI Assistant
        |
        +-- Insights Engine
        |
        +-- Recommendation Engine
        |
        +-- SQLite Database
        |
        +-- Local AI Runtime

The filesystem is the source of truth.

SQLite stores the searchable index and derived information.

The LLM does not directly access the filesystem. It receives structured information through controlled application services.

## 5.2 Frontend Architecture

Technology:

- React.
- TypeScript.
- Vite.
- Tailwind CSS.
- React Router.

Main application sections:

1. Dashboard.
2. File Explorer.
3. Smart Search.
4. AI Assistant.
5. Duplicate Finder.
6. Storage Analytics.
7. Recommendations.
8. Settings.

## 5.3 Backend Architecture

Technology:

- Python.
- FastAPI.
- Pydantic.
- SQLite.
- SQLAlchemy.
- Background processing.

Backend responsibilities:

- API management.
- Filesystem scanning.
- Metadata processing.
- Document extraction.
- Search and retrieval.
- AI integration.
- Recommendation generation.
- Operation validation.

Use modular services rather than placing all functionality inside API route handlers.

## 5.4 Database

SQLite will be the primary database.

Proposed tables:

### files

- id
- path
- name
- extension
- size
- mime_type
- created_at
- modified_at
- sha256
- indexed_at
- scan_status

### folders

- id
- path
- name
- parent_id
- last_scanned_at

### documents

- id
- file_id
- extracted_text
- extraction_status
- extracted_at

### document_chunks

- id
- document_id
- chunk_index
- content
- token_count

### embeddings

- id
- chunk_id
- embedding_reference
- model_name

### recommendations

- id
- recommendation_type
- target_path
- description
- confidence
- status
- created_at

### operation_history

- id
- operation_type
- source_path
- destination_path
- status
- created_at

The embedding implementation may use a local vector index or a SQLite-compatible vector extension. The exact choice will be finalized after benchmarking.

---

# 6. AI and Machine Learning Architecture

## 6.1 Local LLM

Use Ollama as the local inference runtime.

The application should communicate with the model through a backend service.

The model should never be directly exposed to the frontend.

Model selection should depend on:

- Available memory.
- Inference speed.
- Structured-output reliability.
- Quality of instruction following.
- Local hardware capabilities.

## 6.2 Embedding Model

Use Sentence Transformers.

Initial candidate:

all-MiniLM-L6-v2.

Purpose:

Convert text into numerical vectors that represent semantic meaning.

These vectors enable similarity-based retrieval.

## 6.3 Retrieval-Augmented Generation (RAG)

The assistant should use Retrieval-Augmented Generation.

Proposed pipeline:

User Query
    |
Query Processing
    |
Retrieve Relevant Documents
    |
Keyword Search + Semantic Search
    |
Rank Results
    |
Build Context
    |
Local LLM
    |
Grounded Response + File References

The LLM should not receive the entire filesystem.

Only relevant retrieved content should be included in its context.

## 6.4 Hybrid Retrieval

Combine:

- Keyword relevance.
- Semantic similarity.
- Metadata filtering.
- Optional recency signals.

A weighted ranking approach may be introduced after establishing a baseline.

The ranking system must be evaluated against a manually created set of search queries and expected results.

## 6.5 AI Limitations

- Embeddings do not guarantee correct semantic matches.
- LLM responses can contain hallucinations.
- Extracted text may lose document formatting.
- Image-only PDFs require OCR.
- Model inference can be slow.
- Large documents require chunking.
- Private documents should not be sent to external APIs by default.

AI-generated recommendations should remain advisory.

---

# 7. Non-Functional Requirements

## Performance

- Initial indexing should operate incrementally where possible.
- Scanning should not block the API server.
- Large documents should be processed in the background.
- Search should support pagination.
- Unchanged files should not be unnecessarily reprocessed.

## Reliability

- Handle inaccessible files gracefully.
- Handle interrupted indexing.
- Maintain database consistency.
- Log important failures.
- Avoid duplicate index entries.
- Support resuming interrupted tasks.

## Security and Privacy

- Local-first processing.
- No unrestricted filesystem access through the LLM.
- No arbitrary shell execution.
- No automatic deletion.
- Explicit approval for file modifications.
- Configurable scan exclusions.
- Protect the local API from unauthorized access.
- Avoid exposing sensitive file contents in application logs.

## Maintainability

- Modular backend services.
- Type-checked frontend.
- Automated tests.
- Centralized configuration.
- Documented APIs.
- Clear database migrations if schema complexity eventually requires them.

---

# 8. User Interface Requirements

The interface should be modern, minimal and practical.

## Dashboard

Display:

- Total files indexed.
- Total folders indexed.
- Indexed storage.
- File-type distribution.
- Largest directories.
- Recent indexing activity.
- Recommended actions.

## File Explorer

Display:

- Directory tree.
- File listing.
- File metadata.
- Search and filtering.
- File details.

## Smart Search

A central search bar supporting natural-language queries.

Results should include:

- Filename.
- Directory.
- File category.
- Relevant excerpt.
- Relevance indicator.

## AI Assistant

Conversational interface with:

- Query input.
- Assistant responses.
- File references.
- Document summaries.
- Search-result previews.

## Insights

Display:

- Duplicate groups.
- Storage-heavy folders.
- Forgotten files.
- Unorganized directories.
- Recommended actions.

The interface should prioritize clarity, accessibility and usability over decorative visual effects.

---

# 9. Development Roadmap

Development will happen in sequential milestones.

Each milestone requires working software, tests, documentation and technical understanding before moving forward.

## Milestone 1: Filesystem Scanner

Implement:

- Python project setup.
- Recursive filesystem traversal.
- Drive discovery.
- File metadata extraction.
- Error handling.
- Directory exclusions.
- SQLite integration.

Deliverable:

A working filesystem indexing engine.

Learning objectives:

- Python pathlib and os modules.
- Filesystem traversal.
- File metadata.
- Exception handling.
- Iterators and generators.
- SQLite fundamentals.
- Database transactions.

Interview preparation:

- How does recursive directory traversal work?
- What is the difference between pathlib and os?
- How do you handle permission errors?
- What is the difference between file creation and modification timestamps?
- How would you scan millions of files efficiently?
- How do you prevent infinite recursion through symbolic links?

## Milestone 2: File Intelligence

Implement:

- Extension classification.
- Storage analytics.
- SHA-256 hashing.
- Duplicate detection.
- Project discovery.
- Incremental indexing.

Learning objectives:

- Hash functions.
- Algorithmic complexity.
- SQL aggregation.
- Caching.
- File metadata comparison.

Interview preparation:

- Why use SHA-256 for duplicate detection?
- Why group files by size before hashing?
- What is the time complexity of duplicate detection?
- How does incremental indexing reduce work?
- How would you handle modified files?

## Milestone 3: Document Processing

Implement:

- PDF extraction.
- DOCX extraction.
- XLSX extraction.
- PPTX extraction.
- Source-code extraction.
- Document chunking.

Learning objectives:

- Document parsing.
- Text preprocessing.
- Unicode.
- Chunking strategies.
- Background processing.
- Handling malformed input.

Interview preparation:

- How do you extract text from a PDF?
- Why is chunking necessary?
- What happens when a document is too large for an LLM context window?
- What are the limitations of text extraction?

## Milestone 4: Search Engine

Implement:

- SQLite FTS5.
- Metadata filtering.
- Sentence Transformer integration.
- Embedding generation.
- Semantic retrieval.
- Result ranking.

Learning objectives:

- Information retrieval.
- Inverted indexes.
- Embeddings.
- Vector similarity.
- Cosine similarity.
- Search evaluation.

Interview preparation:

- How does full-text search work?
- What is an embedding?
- What is cosine similarity?
- What is the difference between keyword and semantic search?
- How would you improve retrieval quality?

## Milestone 5: AI Assistant

Implement:

- Ollama integration.
- Prompt construction.
- Retrieval-augmented generation.
- Context management.
- Structured responses.
- Grounded file references.

Learning objectives:

- LLM inference.
- Prompt engineering.
- RAG.
- Context windows.
- Hallucinations.
- Model evaluation.

Interview preparation:

- What is RAG?
- Why not send the entire filesystem to an LLM?
- What is the difference between an LLM and an embedding model?
- How do you reduce hallucinations?
- How do you keep private data local?

## Milestone 6: Recommendations

Implement:

- Clutter detection.
- Related-file identification.
- Organization recommendations.
- Recommendation explanations.
- Confidence and evidence tracking.

Learning objectives:

- Rule-based systems.
- Hybrid AI architectures.
- Classification.
- Recommendation systems.
- Explainability.

Interview preparation:

- Why use a hybrid AI approach?
- How do you evaluate classification quality?
- How do you distinguish a recommendation from an actual operation?
- How would you avoid harmful recommendations?

## Milestone 7: Frontend Dashboard

Implement:

- Dashboard.
- File explorer.
- Search interface.
- AI chat.
- Analytics.
- Recommendation panels.

Learning objectives:

- React architecture.
- TypeScript.
- REST APIs.
- API error handling.
- State management.
- Responsive design.

## Milestone 8: Reliability and Finalization

Implement:

- Background indexing.
- Incremental synchronization.
- Filesystem notifications.
- Operation previews.
- Undo support.
- Automated testing.
- Logging.
- Performance evaluation.

Learning objectives:

- Concurrency.
- Background workers.
- Event-driven systems.
- Integration testing.
- Performance profiling.
- Failure recovery.

---

# 10. Learning-First Development Protocol

This section is a mandatory development requirement.

The project must not be developed by blindly generating and copying entire modules.

For every implementation milestone, follow this sequence:

### Step 1: Understand the problem

Explain:

- What problem are we solving?
- Why does this component exist?
- What happens if we don't implement it?
- What alternatives are available?

### Step 2: Understand the concepts

Before coding, explain the relevant concepts with simple examples.

### Step 3: Design the solution

Discuss:

- Architecture.
- Data flow.
- Algorithms.
- Dependencies.
- Trade-offs.

### Step 4: Implement incrementally

Write small, understandable modules.

For each important function, explain:

- Inputs.
- Outputs.
- Internal logic.
- Why the implementation works.
- Potential failure cases.

### Step 5: Test independently

Understand what is being tested and why.

Do not rely only on whether the application appears to work.

### Step 6: Debug and investigate

When something fails:

1. Read the error.
2. Identify the failing component.
3. Form a hypothesis.
4. Investigate the root cause.
5. Implement a fix.
6. Verify the fix.

Avoid blindly replacing working code.

### Step 7: Interview preparation

At the end of each milestone, prepare:

- Conceptual questions.
- Implementation questions.
- Architecture questions.
- Debugging scenarios.
- Complexity analysis.
- Design trade-offs.

### Step 8: Documentation and Git

Each milestone should include:

- A meaningful Git commit.
- Updated README documentation.
- Architecture notes.
- Important technical decisions.
- Lessons learned.

The goal is independent understanding, not merely a working codebase.

---

# 11. Testing Strategy

Testing will be introduced alongside implementation.

## Unit Testing

Use pytest.

Test:

- File metadata extraction.
- File classification.
- Hash generation.
- Duplicate detection.
- Document extraction.
- Chunking.
- Search ranking.

## Integration Testing

Test:

- Scanner and database integration.
- Document extraction and indexing.
- Search and retrieval.
- AI assistant and retrieval pipeline.
- API and frontend integration.

## Edge Cases

Include:

- Empty directories.
- Corrupted files.
- Extremely large files.
- Permission-denied directories.
- Duplicate filenames in different folders.
- Unicode filenames.
- Files with no extensions.
- Files modified during scanning.
- Deleted files.
- Symbolic links.
- Interrupted indexing.

## AI Evaluation

Create a small manually verified evaluation dataset.

Measure:

- Retrieval precision.
- Retrieval recall.
- Relevant results in top K.
- Answer grounding.
- Incorrect document references.

Do not consider an LLM response correct merely because it sounds convincing.

---

# 12. Success Metrics

The project will be evaluated on engineering outcomes rather than arbitrary feature counts.

| Metric | Target |
|---|---|
| File discovery | All accessible files within configured scope |
| Duplicate detection | Correct identification on test dataset |
| Incremental indexing | Unchanged files skipped |
| Search | Relevant results returned in top K |
| Document extraction | Successful extraction for supported test formats |
| AI grounding | Responses supported by retrieved evidence |
| Data safety | No modifications during scanning |
| Reliability | Recoverable from interrupted indexing |
| Testing | Core services covered by automated tests |

Actual performance benchmarks will be established on the development machine rather than assumed in advance.

---

# 13. Security and Safety

FileHolmes has access to potentially sensitive personal information.

Therefore:

- The initial version must be read-only.
- System directories should be excluded by default.
- Protected paths must not be bypassed.
- The LLM must never receive unrestricted filesystem tools.
- No file deletion without explicit confirmation.
- File operations must validate source and destination paths.
- File modifications must be logged.
- Undo operations must be supported where possible.
- External AI providers must remain opt-in.
- Sensitive extracted text must not appear in diagnostic logs.

A local application is not automatically secure simply because it runs on localhost.

---

# 14. Future Enhancements

These features are explicitly outside the initial MVP.

Potential future directions:

- OCR for scanned PDFs.
- Image content understanding.
- Audio and video transcription.
- Git repository intelligence.
- Project dependency analysis.
- File relationship graphs.
- Automatic file-change monitoring.
- Advanced duplicate detection.
- Cross-device indexing.
- Optional desktop packaging.
- User-defined automation rules.
- Advanced semantic reranking.

Each feature should be evaluated based on actual user value before implementation.

---

# 15. Final MVP Definition

The MVP will be considered complete when a user can:

1. Select accessible drives and directories.
2. Index their files and folders.
3. View filesystem statistics.
4. Search by filename and metadata.
5. Identify exact duplicates.
6. Extract text from supported documents.
7. Search document contents.
8. Ask natural-language questions about indexed files.
9. Receive grounded answers with file references.
10. Obtain organization recommendations.
11. Review recommendations without automatically changing files.

All core indexing and search operations must function without an internet connection.

Local AI functionality must also work offline after the required models have been downloaded.

---

# 16. Final Engineering Principle

FileHolmes should demonstrate that its developer understands the difference between:

- Automation and artificial intelligence.
- Keyword search and semantic search.
- Embeddings and language models.
- Retrieval and generation.
- Metadata indexing and document extraction.
- Classification and recommendation.
- AI suggestions and actual filesystem operations.

The objective is not to add AI to every feature.

The objective is to engineer a reliable system in which AI solves problems that conventional programming cannot solve as effectively.

**Definition of success:**

A working product that solves a real problem, has a defensible architecture, can be tested and evaluated, and whose developer can explain every major engineering decision without relying on memorized descriptions.

---

**End of PRD v1.0**