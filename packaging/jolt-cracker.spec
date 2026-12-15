Name:           jolt-cracker
Version:        %{?app_version}%{!?app_version:0.1.0}
Release:        1%{?dist}
Summary:        Find the cuts in Minecraft videos
License:        GPL-3.0-or-later
URL:            https://github.com/MCOperatingSystem/Jolt-Cracker
Source0:        %{name}-%{version}.tar.gz
BuildArch:      noarch
BuildRequires:  desktop-file-utils
Requires:       python3
Requires:       python3-numpy
Requires:       python3-pyqt6
# ffmpeg or ffmpeg-free (Fedora's own)
Requires:       /usr/bin/ffmpeg

%description
Drop in a Minecraft video and get it back with every cut marked with scissors
in the corner. The hunger and heart icons jolt in a pattern set by the game's
tick counter; Jolt Cracker reads the jolts back to ticks, so footage cut out or
swapped in shows up even where the picture looks seamless.

%prep
%autosetup

%build

%install
packaging/install.sh %{buildroot} %{version}

%check
desktop-file-validate %{buildroot}%{_datadir}/applications/jolt-cracker.desktop

%files
%license LICENSE
%doc README.md
%{_bindir}/jolt-cracker
%{_prefix}/lib/jolt-cracker/
%{_datadir}/applications/jolt-cracker.desktop
%{_datadir}/jolt-cracker/
