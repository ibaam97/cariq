import { mergeContents } from '@expo/config-plugins/build/utils/generateCode';
import { type ConfigPlugin, withPodfile } from 'expo/config-plugins';

const withIosDeploymentTarget: ConfigPlugin = (config) => {
  const deploymentTarget = config.ios?.deploymentTarget;
  if (!deploymentTarget) {
    throw new Error('withIosDeploymentTarget requires ios.deploymentTarget');
  }

  return withPodfile(config, (podfileConfig) => {
    // React Native raises native pod targets, but not resource bundles such as Sentry's.
    podfileConfig.modResults.contents = mergeContents({
      src: podfileConfig.modResults.contents,
      tag: 'cariq-pod-deployment-target',
      anchor: /^\s*post_install do \|installer\|/,
      offset: 1,
      comment: '#',
      newSrc: [
        `    minimum_target = Gem::Version.new('${deploymentTarget}')`,
        '    installer.pods_project.targets.each do |target|',
        '      target.build_configurations.each do |configuration|',
        "        current_target = configuration.build_settings['IPHONEOS_DEPLOYMENT_TARGET']",
        "        if Gem::Version.new(current_target || '0') < minimum_target",
        "          configuration.build_settings['IPHONEOS_DEPLOYMENT_TARGET'] = minimum_target.to_s",
        '        end',
        '      end',
        '    end',
      ].join('\n'),
    }).contents;
    return podfileConfig;
  });
};

export default withIosDeploymentTarget;
