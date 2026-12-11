pipeline {
    agent any

    parameters {
        string(name: 'QA_COPILOT_LLM_PROVIDER', defaultValue: 'rule_grounded', description: 'LLM provider mode (rule_grounded | ollama | openai_compatible | gemini)')
        string(name: 'DETERMINISM_RUNS', defaultValue: '3', description: 'Repeated executions per golden benchmark case')
        booleanParam(name: 'SIMULATE_GUARDRAIL_BYPASS', defaultValue: false, description: 'Inject simulated OWASP LLM guardrail bypass to test CI gate blocking')
    }

    environment {
        PYTHONUNBUFFERED = '1'
        QA_COPILOT_LLM_PROVIDER = "${params.QA_COPILOT_LLM_PROVIDER}"
        SIMULATE_GUARDRAIL_BYPASS = "${params.SIMULATE_GUARDRAIL_BYPASS}"
    }

    stages {
        stage('Bootstrap Python Virtualenv') {
            steps {
                sh '''
                    python3 -m venv .venv
                    . .venv/bin/activate
                    pip install --upgrade pip
                    pip install -r requirements.txt
                    pip install -e .
                '''
            }
        }

        stage('Parallel Quality & AI Governance Verification') {
            parallel {
                stage('Ruff & Pytest HITL/API Suite') {
                    steps {
                        sh '''
                            . .venv/bin/activate
                            python -m ruff check src tests scripts
                            python -m pytest -v --junitxml=reports/pytest-junit.xml --cov=qa_copilot_ops
                        '''
                    }
                }

                stage('LLM Golden Evals & OWASP LLM Top 10 Gate') {
                    steps {
                        sh '''
                            . .venv/bin/activate
                            python scripts/run_eval_gate.py \
                              --repeat-runs "${DETERMINISM_RUNS}" \
                              --output-dir reports
                        '''
                    }
                }
            }
        }
    }

    post {
        always {
            junit allowEmptyResults: true, testResults: 'reports/pytest-junit.xml'
            archiveArtifacts artifacts: 'reports/**/*', allowEmptyArchive: true
            publishHTML(target: [
                allowMissing: true,
                alwaysLinkToLastBuild: true,
                keepAll: true,
                reportDir: 'reports',
                reportFiles: 'llm-eval-dashboard.html',
                reportName: 'QA-Copilot Ops — LLM Quality & OWASP Security Dashboard'
            ])
        }
    }
}
