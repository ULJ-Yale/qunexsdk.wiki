function [] = example_matlab_greet(name, times)

%``example_matlab_greet(name, times)``
%
%   Greets whoever is named, from MATLAB.
%
%   ..  qx_command:
%       type: matlab
%
%   Parameters:
%       --name (str, default 'world'):
%           Who to greet.
%
%       --times (int, default 1):
%           How many times to greet them.
%
%   Notes:
%       The arguments are positional, and QuNex fills them in the order of the
%       function line above, quoting each one according to the type documented
%       for it. A parameter with no documented type is passed through as
%       written, with a warning.
%

if nargin < 2 || isempty(times), times = 1; end
if nargin < 1 || isempty(name),  name  = 'world'; end

for n = 1:times
    fprintf('Hello, %s! (from MATLAB)\n', name);
end
