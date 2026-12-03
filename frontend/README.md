# TalentDesk frontend

The frontend is a React application built with Vite. Run `npm install` once, then use:

- `npm run dev` to start the development server.
- `npm run lint` to run ESLint.
- `npm run build` to create the production build.

## Source structure

```text
src/
  app/                       Application shell, authentication state, and route selection
  components/layout/         Shared layout components
  features/
    auth/                    Sign-in and registration
    interviews/              Candidate interview experience
    proctoring/              Candidate exam and recruiter review dashboard
    recruitment/             Job, interview, and exam management
    resume-screening/        Resume upload, ranking, and results
  services/                  Shared API client
  assets/                    Static frontend assets
  main.jsx                   React application bootstrap
```

Feature-specific screens and behavior belong in their feature folder. Reusable UI
belongs in `components/`, and cross-feature infrastructure belongs in `services/`.
The application currently selects screens from the URL hash in `app/App.jsx`.
