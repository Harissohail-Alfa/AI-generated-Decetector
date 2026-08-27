# AI Content Analyzer - Complete Setup

## ✅ Features Implemented

### 1. File Upload & Analysis
- Upload text files (.txt, .pdf, .docx)
- Drag & drop file upload support
- Real-time AI detection with percentage scores

### 2. AI Detection Algorithm
The analyzer uses multi-layered analysis:
- **Text Statistics**: Average sentence length, word length, vocabulary diversity
- **AI Patterns**: Common AI phrases and sentence structures
- **Emotional Language**: Detects human emotional markers
- **Contractions & Punctuation**: Human writing tends to have more colloquialisms
- **Confidence Score**: 30-100% based on text length and signal strength

### 3. Database Storage
All analysis results are stored in `database.db`:
- User accounts (encrypted passwords)
- Analysis results with timestamps
- File names and content previews
- AI/Human percentage scores
- Confidence levels

### 4. Dashboard Features
- View analysis history
- Statistics (documents uploaded, content analyzed)
- User profile information
- Quick access to file analysis

## 🚀 How to Use

### 1. Start the Server
```bash
python app.py
```

### 2. Access the Application
Open browser: `http://172.20.1.250:5000`

### 3. Register/Login
- Click "Register" to create a new account
- Or use existing credentials to login

### 4. Analyze Content
1. Click "Analyze Content" on the dashboard
2. Upload a file or drag & drop
3. Wait for analysis to complete
4. View results with AI percentage and confidence score

### 5. View History
All past analyses are saved and can be viewed anytime

## 📊 Analysis Results Display
- **AI Percentage**: How likely the content is AI-generated (0-100%)
- **Human Percentage**: Likelihood of human authorship (0-100%)
- **Confidence**: How reliable the analysis is
- **Content Preview**: First 200 characters of the analyzed text

## 📁 Project Structure

```
pro/
├── app.py                 # Main Flask application
├── ai_detector.py        # AI detection algorithm
├── login.html            # Login/Register page
├── dashboard.html        # Dashboard page
├── database.db           # SQLite database with all data
├── README.md             # Documentation
└── __pycache__/         # Python cache
```

## 🔐 Security Features
- Passwords hashed with Werkzeug security
- Session management for user authentication
- Protected routes (analyze, dashboard)
- Database constraints for data integrity

## 📝 Database Tables

### users
- id, name, email, password (hashed)

### documents
- id, user_id, content

### analysis_results
- id, user_id, file_name, content_preview, ai_percentage, human_percentage, confidence, uploaded_at

## ✨ Key Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/` | GET/POST | Login page |
| `/register` | GET/POST | Registration |
| `/dashboard` | GET | Dashboard (protected) |
| `/analyze` | GET/POST | Analyze page (protected) |
| `/api/login` | POST | Login API |
| `/api/register` | POST | Register API |
| `/api/analyze` | POST | File upload & analysis (protected) |
| `/api/analysis-history` | GET | Get user's analysis history (protected) |
| `/api/user-stats` | GET | Get user statistics (protected) |
| `/analysis/<id>` | GET | View specific analysis result (protected) |
| `/logout` | GET | Logout |

## 🎯 Next Steps (Optional)
- Add email verification
- Implement advanced ML models for better AI detection
- Add batch analysis for multiple files
- Export results as PDF/CSV
- Add user collaboration features

---

**Version**: 1.0
**Last Updated**: 2026-07-11
