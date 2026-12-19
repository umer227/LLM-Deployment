// Runs at every Jenkins start: creates the pipeline job "p5-llm-deployment" whose Jenkinsfile
// is read from the GitHub repository (Pipeline script from SCM).
import hudson.plugins.git.BranchSpec
import hudson.plugins.git.GitSCM
import hudson.plugins.git.UserRemoteConfig
import jenkins.model.Jenkins
import jenkins.model.JenkinsLocationConfiguration
import org.jenkinsci.plugins.workflow.cps.CpsScmFlowDefinition
import org.jenkinsci.plugins.workflow.job.WorkflowJob

def j = Jenkins.get()
def loc = JenkinsLocationConfiguration.get()
loc.setUrl('http://127.0.0.1:8095/')
loc.save()

def repo = System.getenv('P5_GIT_URL') ?: 'https://github.com/umer227/LLM-Deployment.git'
def scm = new GitSCM([new UserRemoteConfig(repo, 'origin', null, null)],
                     [new BranchSpec('*/main')], null, null, [])
def flow = new CpsScmFlowDefinition(scm, 'jenkins/Jenkinsfile')
flow.setLightweight(true)

def name = 'p5-llm-deployment'
def job = j.getItem(name) ?: j.createProject(WorkflowJob, name)
job.setDescription('Project 5 CI/CD: checkout (GitHub) -> build images -> tests -> push (local registry) -> deploy (Minikube p5)')
job.setDefinition(flow)
job.save()
println "Job '${name}' created/updated from ${repo} (jenkins/Jenkinsfile)"
