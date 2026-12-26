import { Link, useNavigate } from 'react-router-dom';
import { ArrowRight, ArrowUpRight, BadgeCheck, HeartHandshake, ShieldCheck, Siren, Sparkles } from 'lucide-react';
import { useAppStore } from '../store/useAppStore';
import { Avatar, Logo } from '../components/ui';
import { AreaMap } from '../components/MapPicker';
import { CategoryGlyph } from '../components/glyphs';

export function RoleGate() {
  const navigate = useNavigate();
  const citizenSignedIn = useAppStore((s) => s.citizen.signedIn);
  const volunteerSignedIn = useAppStore((s) => s.volunteer.signedIn);
  const adminSignedIn = useAppStore((s) => s.admin.signedIn);
  const citizenName = useAppStore((s) => s.citizen.profile.name.split(' ')[0]);
  const volunteerName = useAppStore((s) => s.volunteer.profile.name.split(' ')[0]);

  const enterCitizen = () => navigate(citizenSignedIn ? '/citizen/home' : '/citizen/welcome');
  const enterVolunteer = () => navigate(volunteerSignedIn ? '/volunteer/home' : '/volunteer/welcome');

  return (
    <div className="gate">
      <header className="gate__nav">
        <Link to="/" className="gate__logo" aria-label="HelpX home">
          <Logo />
        </Link>
        <div className="gate__nav-right">
          <span className="gate__nav-note">
            <ShieldCheck size={15} /> A safer way to ask &amp; offer
          </span>
          <Link to={adminSignedIn ? '/admin' : '/admin/login'} className="gate__admin-link">
            Admin console <ArrowUpRight size={15} />
          </Link>
        </div>
      </header>

      <main className="gate__main">
        <section className="gate__hero">
          <div className="gate__eyebrow">
            <span className="gate__eyebrow-dot" />
            Neighbours helping neighbours · New Delhi
          </div>
          <h1 className="gate__title">
            A little help.
            <br />
            <em>A lot of heart.</em>
          </h1>
          <p className="gate__lede">
            HelpX connects you with verified neighbours who are happy to lend a hand — for the everyday things, and
            for the moments that can’t wait.
          </p>

          <div className="gate__trust">
            <div className="avatar-stack" aria-hidden>
              <Avatar name="A neighbour" color="#C96A4B" size="sm" />
              <Avatar name="A volunteer" color="#14634E" size="sm" />
              <Avatar name="A student" color="#8A5E9E" size="sm" />
            </div>
            <div className="gate__trust-copy">
              <span>
                <b>Verified people, real requests.</b> Identity checks are reviewed by a human admin.
              </span>
              <span className="gate__trust-stars">
                <ShieldCheck size={13} /> First name &amp; area only until you confirm a volunteer
              </span>
            </div>
          </div>

          <div className="gate-visual" aria-hidden>
            <div className="gate-visual__map">
              <AreaMap lat={28.5893} lng={77.2198} showLabels={false} />
              <span className="gate-visual__pulse gate-visual__pulse--one" />
              <span className="gate-visual__pulse gate-visual__pulse--two" />
            </div>

            <div className="gate-float gate-float--volunteer">
              <Avatar name="Arjun Mehta" color="#C96A4B" size="md" />
              <div>
                <span className="gate-float__kicker">
                  <BadgeCheck size={13} /> Example · volunteer confirmed
                </span>
                <b>A verified volunteer accepted</b>
                <small>Exact address shared only after you confirm</small>
              </div>
              <span className="gate-float__time">…</span>
            </div>

            <div className="gate-float gate-float--request">
              <CategoryGlyph category="grocery_household" size="sm" />
              <div>
                <b>Carry grocery bags upstairs</b>
                <small>Approx. area · Low priority · Example</small>
              </div>
              <span className="gate-float__points">pts</span>
            </div>

            <div className="gate-float gate-float--sos">
              <span className="gate-float__sos-icon">
                <Siren size={18} />
              </span>
              <div>
                <b>Emergency? Start with 112.</b>
                <small>One tap to call, then alert nearby volunteers.</small>
              </div>
            </div>

            <div className="gate-visual__badge">
              <span className="gate-visual__badge-icon">
                <HeartHandshake size={18} />
              </span>
              <div>
                <b>HelpX is not an emergency service</b>
                <small>Alerts reach opted-in nearby volunteers. No SMS is sent.</small>
              </div>
            </div>
          </div>
        </section>

        <section className="gate__choose" aria-label="Choose an app">
          <div className="gate__choose-head">
            <span className="eyebrow">Choose your side of the story</span>
            <h2>Where are you starting?</h2>
            <p>Pick an app to step inside. You can switch between them whenever you like.</p>
          </div>

          <div className="role-stack">
            <button type="button" className="role-card role-card--citizen" onClick={enterCitizen}>
              <div className="role-card__top">
                <span className="role-card__icon">
                  <HeartHandshake size={24} />
                </span>
                <span className="role-card__arrow">
                  <ArrowUpRight size={20} />
                </span>
              </div>
              <div className="role-card__copy">
                <span className="role-card__kicker">{citizenSignedIn ? `Signed in as ${citizenName}` : 'Citizen app'}</span>
                <h3>I need a hand</h3>
                <p>Ask for everyday help, choose your volunteer, track them on the way, or raise an SOS in seconds.</p>
              </div>
              <div className="role-card__tags">
                <span>Request help</span>
                <span>Choose your volunteer</span>
                <span>SOS + 112</span>
              </div>
              <div className="role-card__foot">
                <span className="role-card__screens">Request → offers → confirmation</span>
                <span className="role-card__go">
                  {citizenSignedIn ? `Continue as ${citizenName}` : 'Open Citizen app'} <ArrowRight size={16} />
                </span>
              </div>
            </button>

            <button type="button" className="role-card role-card--volunteer" onClick={enterVolunteer}>
              <span className="role-card__glow" aria-hidden />
              <div className="role-card__top">
                <span className="role-card__icon">
                  <Sparkles size={24} />
                </span>
                <span className="role-card__arrow">
                  <ArrowUpRight size={20} />
                </span>
              </div>
              <div className="role-card__copy">
                <span className="role-card__kicker">{volunteerSignedIn ? `Signed in as ${volunteerName}` : 'Volunteer app'}</span>
                <h3>I can lend a hand</h3>
                <p>See who needs help nearby, offer the skills you have, and turn spare hours into points and certificates.</p>
              </div>
              <div className="role-card__tags">
                <span>Nearby requests</span>
                <span>Photo proof</span>
                <span>Points &amp; certificates</span>
              </div>
              <div className="role-card__foot">
                <span className="role-card__screens">For students &amp; adults</span>
                <span className="role-card__go">
                  {volunteerSignedIn ? `Continue as ${volunteerName}` : 'Open Volunteer app'} <ArrowRight size={16} />
                </span>
              </div>
            </button>
          </div>

          <div className="gate__admin-row">
            <div>
              <b>Here to keep things running?</b>
              <span>Verification queue, SOS monitor, reports and platform settings.</span>
            </div>
            <Link to={adminSignedIn ? '/admin' : '/admin/login'} className="btn btn--secondary btn--sm">
              <span className="btn__icon">
                <ShieldCheck size={16} />
              </span>
              <span className="btn__label">Admin dashboard</span>
              <span className="btn__icon btn__icon--right">
                <ArrowRight size={15} />
              </span>
            </Link>
          </div>
        </section>
      </main>

      <footer className="gate__foot">
        <span>
          HelpX · Neighbour-to-neighbour help in New Delhi · Not an emergency service — call 112 · No SMS or push is sent; updates arrive by in-app refresh.
        </span>
      </footer>
    </div>
  );
}
