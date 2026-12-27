node('docker-build-agent') {
  checkout scm
  def build = load 'cambrian/deploy/jenkins/pipeline.groovy'
  build.run('firefox')
}
